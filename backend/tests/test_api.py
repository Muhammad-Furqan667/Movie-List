"""The HTTP API, with OMDb replaced by captured real responses."""

from __future__ import annotations

import logging

from tests.conftest import TEST_KEY

TOY_STORY, GODFATHER, DARK_KNIGHT = "tt0114709", "tt0068646", "tt0468569"
OPPENHEIMER, MADNESS = "tt15398776", "tt29258696"


def error_code(response) -> str:
    return response.json()["error"]["code"]


# ------------------------------------------------------------------ basics
def test_health(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok" and body["catalogSize"] > 15000 and body["omdbConfigured"] is True


def test_genres_endpoint(client):
    genres = client.get("/api/genres").json()["genres"]
    assert "Comedy" in genres and "Foreign" not in genres


def test_cors_allows_the_configured_frontend_only(client):
    ok = client.get("/api/health", headers={"Origin": "http://localhost:3000"})
    other = client.get("/api/health", headers={"Origin": "http://evil.example"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert "access-control-allow-origin" not in other.headers


# ------------------------------------------------------------- OMDb proxy
def test_search_passes_omdb_data_through_and_defaults_to_movies(client, fake_omdb):
    body = client.get("/api/omdb/search", params={"s": "inception"}).json()
    assert body["Response"] == "True" and body["Search"][0]["Title"] == "Inception"
    assert body["totalResults"] == "42"
    sent = fake_omdb.upstream_params[0]
    assert sent["s"] == "inception" and sent["type"] == "movie" and sent["page"] == "1"


def test_special_characters_in_the_query_are_encoded(client, fake_omdb):
    client.get("/api/omdb/search", params={"s": "batman & robin #1"})
    assert fake_omdb.upstream_params[0]["s"] == "batman & robin #1"


def test_search_not_found_is_a_normal_answer(client):
    r = client.get("/api/omdb/search", params={"s": "zzzqqqxxx"})
    assert r.status_code == 200 and r.json() == {"Response": "False", "Error": "Movie not found!"}


def test_repeated_requests_are_served_from_cache(client, fake_omdb):
    for _ in range(3):
        client.get("/api/omdb/search", params={"s": "batman"})
        client.get(f"/api/omdb/movie/{DARK_KNIGHT}")
    assert len(fake_omdb.requests) == 2


def test_movie_details_pass_through(client):
    body = client.get(f"/api/omdb/movie/{DARK_KNIGHT}").json()
    assert body["Title"] == "The Dark Knight" and body["Actors"].startswith("Christian Bale")


def test_bad_inputs_are_rejected_with_the_standard_error_shape(client, fake_omdb):
    for url in ("/api/omdb/movie/not-an-id", "/api/omdb/search", "/api/omdb/search?s=x&page=0",
                "/api/omdb/search?s=x&type=game", "/api/recommendations/similar/xyz"):
        r = client.get(url)
        assert r.status_code == 422 and error_code(r) == "invalid_request", url
    assert fake_omdb.requests == []


def test_the_api_key_is_sent_upstream_but_never_exposed(client, fake_omdb, caplog):
    caplog.set_level(logging.DEBUG)
    responses = [client.get("/api/omdb/search", params={"s": "inception"}),
                 client.get(f"/api/omdb/movie/{DARK_KNIGHT}"),
                 client.get("/api/health")]
    assert fake_omdb.upstream_params[0]["apikey"] == TEST_KEY
    for r in responses:
        assert TEST_KEY not in r.text and TEST_KEY not in str(dict(r.headers))
    assert TEST_KEY not in caplog.text


# ------------------------------------------------------ upstream failures
def test_missing_api_key_is_a_clear_503(make_client):
    r = make_client(api_key="").get("/api/omdb/search", params={"s": "inception"})
    assert r.status_code == 503 and error_code(r) == "omdb_not_configured"


def test_rejected_api_key_is_reported_as_a_server_problem(client, fake_omdb):
    fake_omdb.mode = "invalid_key"
    r = client.get("/api/omdb/search", params={"s": "inception"})
    assert r.status_code == 502 and error_code(r) == "upstream_auth"
    assert "Invalid API key" not in r.text


def test_daily_limit_is_reported_as_429(client, fake_omdb):
    fake_omdb.mode = "limit"
    r = client.get("/api/omdb/search", params={"s": "inception"})
    assert r.status_code == 429 and error_code(r) == "rate_limited"


def test_network_failure_timeout_and_server_errors(client, fake_omdb):
    expected = {"down": (502, "upstream_unavailable"), "timeout": (504, "upstream_timeout"),
                "server_error": (502, "upstream_unavailable"), "garbage": (502, "upstream_bad_response")}
    for i, (mode, (status, code)) in enumerate(expected.items()):
        fake_omdb.mode = mode
        r = client.get("/api/omdb/search", params={"s": f"query{i}"})
        assert (r.status_code, error_code(r)) == (status, code), mode


def test_errors_are_not_cached(client, fake_omdb):
    fake_omdb.mode = "down"
    assert client.get("/api/omdb/search", params={"s": "inception"}).status_code == 502
    fake_omdb.mode = "ok"
    assert client.get("/api/omdb/search", params={"s": "inception"}).status_code == 200


# ---------------------------------------------- A: similar-movie endpoint
def test_similar_for_a_catalog_movie(client, fake_omdb):
    r = client.get(f"/api/recommendations/similar/{TOY_STORY}", params={"limit": 6})
    body = r.json()
    assert r.status_code == 200 and body["source"] == "catalog" and len(body["movies"]) == 6
    assert body["movies"][0]["title"] == "Toy Story 2"
    assert TOY_STORY not in [m["imdbID"] for m in body["movies"]]
    first = body["movies"][0]
    assert first["poster"].startswith("https://image.tmdb.org/") and first["matchPercent"] > 50
    assert first["reasons"] and first["rating"]
    assert fake_omdb.requests == []          # catalog movies need no OMDb call at all


def test_similar_default_limit_is_eight_and_max_is_twenty(client):
    assert len(client.get(f"/api/recommendations/similar/{GODFATHER}").json()["movies"]) == 8
    assert client.get(f"/api/recommendations/similar/{GODFATHER}?limit=21").status_code == 422


def test_similar_for_a_new_movie_uses_omdb_details(client, fake_omdb):
    r = client.get(f"/api/recommendations/similar/{OPPENHEIMER}")
    body = r.json()
    assert r.status_code == 200 and body["source"] == "details" and len(body["movies"]) == 8
    assert fake_omdb.upstream_params[0]["plot"] == "full"
    assert any("Christopher Nolan" in " ".join(m["reasons"]) for m in body["movies"])


def test_similar_for_a_movie_with_sparse_data(client):
    r = client.get(f"/api/recommendations/similar/{MADNESS}")
    assert r.status_code == 200 and len(r.json()["movies"]) == 8


def test_similar_for_an_unknown_id_is_404(client):
    r = client.get("/api/recommendations/similar/tt9999999")
    assert r.status_code == 404 and error_code(r) == "movie_not_found"


def test_similar_for_a_new_movie_reports_omdb_outages(client, fake_omdb):
    fake_omdb.mode = "down"
    r = client.get(f"/api/recommendations/similar/{OPPENHEIMER}")
    assert r.status_code == 502 and error_code(r) == "upstream_unavailable"


# ------------------------------------------------ B: for-you endpoint
def test_for_you_without_any_history_returns_top_rated(client):
    r = client.post("/api/recommendations/for-you", json={})
    body = r.json()
    assert r.status_code == 200 and body["strategy"] == "popular" and len(body["movies"]) == 10
    assert body["movies"][0]["matchPercent"] is None and body["movies"][0]["reasons"]


def test_for_you_with_genres_only(client):
    body = client.post("/api/recommendations/for-you", json={"genres": ["Horror"], "limit": 5}).json()
    assert body["strategy"] == "genres_popular" and len(body["movies"]) == 5
    assert all("Horror" in m["genres"] for m in body["movies"])


def test_for_you_with_ratings_is_personalised_and_skips_watched_movies(client):
    payload = {"ratings": [{"imdbID": TOY_STORY, "rating": 10}], "exclude": ["tt0120363"]}
    body = client.post("/api/recommendations/for-you", json=payload).json()
    ids = [m["imdbID"] for m in body["movies"]]
    # tt0120363 is Toy Story 2: excluded, so Toy Story 3 becomes the best match
    assert body["strategy"] == "personalized" and body["movies"][0]["title"] == "Toy Story 3"
    assert TOY_STORY not in ids and "tt0120363" not in ids


def test_different_preferences_give_different_lists(client):
    a = client.post("/api/recommendations/for-you", json={"ratings": [{"imdbID": TOY_STORY, "rating": 10}]}).json()
    b = client.post("/api/recommendations/for-you", json={"ratings": [{"imdbID": GODFATHER, "rating": 10}]}).json()
    assert {m["imdbID"] for m in a["movies"]}.isdisjoint({m["imdbID"] for m in b["movies"]})


def test_for_you_looks_up_rated_movies_missing_from_the_dataset(client, fake_omdb):
    payload = {"ratings": [{"imdbID": OPPENHEIMER, "rating": 10}]}
    body = client.post("/api/recommendations/for-you", json=payload).json()
    assert body["strategy"] == "personalized"
    assert [p["i"] for p in fake_omdb.upstream_params] == [OPPENHEIMER]


def test_for_you_survives_omdb_failing_for_unknown_movies(client, fake_omdb):
    fake_omdb.mode = "down"
    payload = {"ratings": [{"imdbID": OPPENHEIMER, "rating": 10}], "genres": ["Drama"]}
    r = client.post("/api/recommendations/for-you", json=payload)
    assert r.status_code == 200 and r.json()["strategy"] == "genres_popular"


def test_for_you_limits_how_many_unknown_movies_it_looks_up(client, fake_omdb):
    ratings = [{"imdbID": f"tt{9000000 + i}", "rating": 9} for i in range(20)]
    client.post("/api/recommendations/for-you", json={"ratings": ratings})
    assert len(fake_omdb.requests) == 5


def test_for_you_validates_input(client):
    bad = [{"ratings": [{"imdbID": TOY_STORY, "rating": 11}]},
           {"ratings": [{"imdbID": "nope", "rating": 5}]},
           {"limit": 0}, {"limit": 50}, {"genres": "Action"}]
    for payload in bad:
        r = client.post("/api/recommendations/for-you", json=payload)
        assert r.status_code == 422 and error_code(r) == "invalid_request", payload
