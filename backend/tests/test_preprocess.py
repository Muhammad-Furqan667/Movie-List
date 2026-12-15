from app.ml.features import map_omdb_genres, meta_from_omdb
from app.ml.preprocess import light_stem, name_token, tokenize_text


def test_tokenize_lowercases_drops_stopwords_numbers_and_short_words():
    assert tokenize_text("The Heist of 2010: a team of ROBBERS!") == ["heist", "team", "robber"]


def test_plurals_fold_together():
    assert tokenize_text("toy toys heist heists") == ["toy", "toy", "heist", "heist"]
    assert light_stem("glass") == "glass" and light_stem("bus") == "bus"


def test_stopword_check_also_applies_after_stemming():
    assert "come" not in tokenize_text("toy comes to life")


def test_accents_are_removed():
    assert tokenize_text("Amélie café") == ["amelie", "cafe"]
    assert name_token("Penélope Cruz") == "penelopecruz"


def test_name_token_collapses_multiword_names():
    assert name_token("Christopher Nolan") == "christophernolan"
    assert name_token(None) == "" and name_token("") == ""


def test_empty_text_gives_no_tokens():
    assert tokenize_text(None) == [] and tokenize_text("") == []


def test_omdb_genres_are_mapped_to_catalog_names():
    assert map_omdb_genres("Adventure, Sci-Fi, Thriller") == ["Adventure", "Science Fiction", "Thriller"]
    assert map_omdb_genres("Biography, Drama, History") == ["History", "Drama"]
    assert map_omdb_genres("Sport, Reality-TV") == []
    assert map_omdb_genres("N/A") == []


def test_meta_from_omdb_inception(omdb_data):
    meta = meta_from_omdb(omdb_data["details"]["tt1375666"])
    assert meta.title == "Inception" and meta.year == "2010"
    assert meta.director == ["Christopher Nolan"]
    assert meta.cast[0] == "Leonardo DiCaprio"
    assert "subconscious" in meta.overview


def test_meta_from_omdb_handles_na_fields(omdb_data):
    meta = meta_from_omdb(omdb_data["details"]["tt29258696"])
    assert meta.overview == "" and meta.director == []


def test_meta_from_omdb_rejects_error_responses(omdb_data):
    assert meta_from_omdb(omdb_data["search_notfound"]) is None
    assert meta_from_omdb({}) is None
