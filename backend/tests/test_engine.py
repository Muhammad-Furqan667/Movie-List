"""The recommender on the real 15k-movie catalog: relevance, preferences, fallbacks."""

from __future__ import annotations

import numpy as np
import pytest

from app.ml.engine import (
    MATCH_REFERENCE_SCORE,
    RatedItem,
    label_for_percent,
    match_percent,
)
from app.ml.features import meta_from_omdb
from scripts.calibrate_match import top1_scores

TOY_STORY, NEMO, GODFATHER = "tt0114709", "tt0266543", "tt0068646"
DARK_KNIGHT, INCEPTION, SHINING = "tt0468569", "tt1375666", "tt0081505"


def titles(engine, recs):
    return [engine.df.at[r.index, "title"] for r in recs]


def genres_of(engine, rec):
    return set(engine._genres[rec.index])


# ------------------------------------------------------------------ catalog
def test_catalog_is_large_unique_and_clean(recommender):
    assert recommender.n_movies > 15000
    assert len(set(recommender.imdb_ids)) == recommender.n_movies
    assert all(i.startswith("tt") for i in recommender.imdb_ids)
    assert recommender.X.shape == (recommender.n_movies, recommender.n_features)


def test_feature_rows_are_unit_length(recommender):
    norms = np.sqrt(np.asarray(recommender.X.multiply(recommender.X).sum(axis=1)).ravel())
    assert np.allclose(norms[norms > 0], 1.0)


def test_genre_choices_exclude_unhelpful_labels(recommender):
    genres = recommender.genres()
    assert "Action" in genres and "Science Fiction" in genres
    assert "Foreign" not in genres and "TV Movie" not in genres


# ---------------------------------------------------- A: movie-based results
def test_similar_returns_requested_count_sorted_without_the_query_movie(recommender):
    recs = recommender.similar_to_id(TOY_STORY, 10)
    assert len(recs) == 10
    percents = [r.percent for r in recs]
    assert percents == sorted(percents, reverse=True)
    assert all(0.0 <= r.score <= 1.0 for r in recs)
    assert TOY_STORY not in [recommender.imdb_ids[r.index] for r in recs]


@pytest.mark.parametrize("query,expected_in_top3", [
    (TOY_STORY, {"Toy Story 2", "Toy Story 3"}),
    (DARK_KNIGHT, {"Batman Begins", "The Dark Knight Rises"}),
    (NEMO, {"Finding Dory"}),
])
def test_sequels_and_franchise_films_rank_at_the_top(recommender, query, expected_in_top3):
    top3 = set(titles(recommender, recommender.similar_to_id(query, 3)))
    assert expected_in_top3 <= top3


def test_godfather_part_two_is_the_best_match_for_the_godfather(recommender):
    assert titles(recommender, recommender.similar_to_id(GODFATHER, 1)) == ["The Godfather: Part II"]


def test_different_movies_get_different_recommendations(recommender):
    lists = [set(titles(recommender, recommender.similar_to_id(m, 8)))
             for m in (TOY_STORY, GODFATHER, SHINING, INCEPTION)]
    for i in range(len(lists)):
        for j in range(i + 1, len(lists)):
            overlap = len(lists[i] & lists[j]) / 8
            assert overlap <= 0.25, (i, j, lists[i] & lists[j])


def test_recommendations_share_something_with_the_query(recommender):
    """Every result should come with at least one human-readable reason."""
    for rec in recommender.similar_to_id(INCEPTION, 8):
        assert rec.reasons, recommender.df.at[rec.index, "title"]


def test_reasons_name_the_shared_director_and_cast(recommender):
    first = recommender.similar_to_id(DARK_KNIGHT, 1)[0]
    text = " ".join(first.reasons)
    assert "Christopher Nolan" in text and "Christian Bale" in text


def test_every_catalog_movie_can_be_queried(recommender):
    rng = np.random.default_rng(7)
    for i in rng.choice(recommender.n_movies, 40, replace=False):
        recs = recommender.similar_to_id(recommender.imdb_ids[i], 5)
        assert len(recs) == 5


def test_match_scale_calibration_still_holds(recommender):
    p75 = float(np.percentile(top1_scores(recommender, n=300), 75))
    assert abs(p75 - MATCH_REFERENCE_SCORE) < 0.05


def test_match_percent_and_labels():
    assert match_percent(None) is None and label_for_percent(None) is None
    assert match_percent(0.0) == 1 and match_percent(5.0) == 99
    assert match_percent(MATCH_REFERENCE_SCORE / 2) == 50
    assert label_for_percent(80) == "Great match"
    assert label_for_percent(60) == "Good match"
    assert label_for_percent(20) == "Worth a look"


def test_describe_builds_ui_ready_payload(recommender):
    rec = recommender.similar_to_id(TOY_STORY, 1)[0]
    d = recommender.describe(rec)
    assert d["imdbID"].startswith("tt") and d["title"] and d["year"]
    assert d["poster"].startswith("https://image.tmdb.org/t/p/w342/")
    assert len(d["overview"]) <= 180
    assert 0 < d["matchPercent"] <= 99 and d["matchLabel"]
    assert isinstance(d["genres"], list) and d["rating"] is not None


# ----------------------------------------------- movies outside the catalog
def test_new_movie_is_projected_from_its_omdb_details(recommender, omdb_data):
    meta = meta_from_omdb(omdb_data["details"]["tt15398776"])   # Oppenheimer (2023)
    assert not recommender.has(meta.imdb_id)
    recs = recommender.similar_to_meta(meta, 8)
    assert len(recs) == 8
    assert any("Christopher Nolan" in " ".join(r.reasons) for r in recs)
    assert any({"History"} & genres_of(recommender, r) for r in recs)


def test_metadata_for_a_catalog_movie_lands_close_to_its_own_row(recommender, omdb_data):
    meta = meta_from_omdb(omdb_data["details"]["tt0468569"])    # The Dark Knight
    top = set(titles(recommender, recommender.similar_to_meta(meta, 5)))
    assert {"Batman Begins", "The Dark Knight Rises"} <= top


def test_movie_with_almost_no_metadata_still_returns_something(recommender, omdb_data):
    meta = meta_from_omdb(omdb_data["details"]["tt29258696"])   # Madness Inception: Action only
    recs = recommender.similar_to_meta(meta, 5)
    assert len(recs) == 5


# ----------------------------------------------- B: user preference results
def test_ratings_drive_the_recommendations(recommender):
    kids = recommender.recommend_for_profile(
        [RatedItem(TOY_STORY, 10), RatedItem(NEMO, 9)], [], limit=8)
    crime = recommender.recommend_for_profile([RatedItem(GODFATHER, 10)], [], limit=8)
    assert kids.strategy == crime.strategy == "personalized"
    kid_titles, crime_titles = set(titles(recommender, kids.items)), set(titles(recommender, crime.items))
    assert "Toy Story 2" in kid_titles and "The Godfather: Part II" in crime_titles
    assert not kid_titles & crime_titles


def test_results_explain_which_liked_movie_they_come_from(recommender):
    res = recommender.recommend_for_profile([RatedItem(TOY_STORY, 9)], [], limit=3)
    assert res.items[0].reasons[0] == "Because you liked Toy Story"


def test_favourite_genres_change_the_list(recommender):
    rated = [RatedItem(DARK_KNIGHT, 9), RatedItem(INCEPTION, 9)]
    plain = recommender.recommend_for_profile(rated, [], limit=10)
    comedy = recommender.recommend_for_profile(rated, ["Comedy"], limit=10)
    assert set(titles(recommender, plain.items)) != set(titles(recommender, comedy.items))
    comedies_plain = sum("Comedy" in genres_of(recommender, r) for r in plain.items)
    comedies_pref = sum("Comedy" in genres_of(recommender, r) for r in comedy.items)
    assert comedies_pref > comedies_plain
    # ...but the rated movies still matter: Batman films are still near the top
    assert {"The Dark Knight Rises", "Batman Begins"} & set(titles(recommender, comedy.items)[:5])


def test_low_ratings_push_similar_movies_away(recommender):
    res = recommender.recommend_for_profile(
        [RatedItem(GODFATHER, 10), RatedItem(TOY_STORY, 1)], [], limit=10)
    got = set(titles(recommender, res.items))
    assert "Toy Story 2" not in got and "Toy Story 3" not in got
    assert "The Godfather: Part II" in got


def test_rated_and_excluded_movies_are_never_recommended(recommender):
    watched = {recommender.imdb_ids[r.index] for r in recommender.similar_to_id(TOY_STORY, 3)}
    res = recommender.recommend_for_profile([RatedItem(TOY_STORY, 10)], [], exclude_ids=watched, limit=10)
    ids = {recommender.imdb_ids[r.index] for r in res.items}
    assert TOY_STORY not in ids and not (ids & watched)


def test_rating_for_unknown_movie_uses_its_details(recommender, omdb_data):
    meta = meta_from_omdb(omdb_data["details"]["tt15398776"])
    res = recommender.recommend_for_profile([RatedItem(meta.imdb_id, 10, meta)], [], limit=6)
    assert res.strategy == "personalized"
    assert any("Because you liked Oppenheimer" in " ".join(r.reasons) for r in res.items)


# --------------------------------------------------------- cold-start paths
def test_no_history_falls_back_to_top_rated_movies(recommender):
    res = recommender.recommend_for_profile([], [], limit=10)
    assert res.strategy == "popular" and len(res.items) == 10
    assert all(r.score is None and r.reasons for r in res.items)
    quality = [recommender.quality[r.index] for r in res.items]
    assert quality == sorted(quality, reverse=True) and min(quality) > 0.99


def test_only_genres_gives_popular_movies_in_those_genres(recommender):
    res = recommender.recommend_for_profile([], ["Horror", "Thriller"], limit=10)
    assert res.strategy == "genres_popular" and len(res.items) == 10
    assert all(genres_of(recommender, r) & {"Horror", "Thriller"} for r in res.items)
    # movies that match both genres come before movies that match one
    both = [{"Horror", "Thriller"} <= genres_of(recommender, r) for r in res.items]
    assert both[:5] == [True] * 5


def test_unknown_genre_names_are_ignored(recommender):
    res = recommender.recommend_for_profile([], ["Not A Genre"], limit=5)
    assert res.strategy == "popular"


def test_genre_matching_ignores_case(recommender):
    a = recommender.recommend_for_profile([], ["horror"], limit=5)
    b = recommender.recommend_for_profile([], ["Horror"], limit=5)
    assert titles(recommender, a.items) == titles(recommender, b.items)


def test_only_low_ratings_do_not_produce_inverted_nonsense(recommender):
    res = recommender.recommend_for_profile([RatedItem(TOY_STORY, 1)], [], limit=5)
    assert res.strategy == "popular"
    res = recommender.recommend_for_profile([RatedItem(TOY_STORY, 1)], ["Horror"], limit=5)
    assert res.strategy == "genres_popular"
    assert "Toy Story" not in titles(recommender, res.items)


def test_mid_ratings_alone_carry_no_signal(recommender):
    res = recommender.recommend_for_profile([RatedItem(TOY_STORY, 5.5)], [], limit=5)
    assert res.strategy == "popular"


def test_shown_match_percentages_never_increase_down_the_list(recommender):
    for movie_id in (TOY_STORY, "tt1375666", "tt0468569"):
        percents = [r.percent for r in recommender.similar_to_id(movie_id, 8)]
        assert percents == sorted(percents, reverse=True)


def test_obscure_film_sharing_two_rare_keywords_ranks_below_well_known_related_ones(recommender):
    """Inception: 'Bottom of the World' (24 votes) used to rank #1 on two shared keywords."""
    titles = [recommender.df.at[r.index, "title"] for r in recommender.similar_to_id("tt1375666", 8)]
    assert titles[0] != "Bottom of the World"
    for well_known in ("Memento", "Interstellar", "The Dark Knight"):
        assert titles.index(well_known) < titles.index("Bottom of the World")
