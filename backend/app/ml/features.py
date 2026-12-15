"""Which movie properties become features, and how much each one counts.

A movie is described by five *blocks* of tokens. Each block gets its own TF-IDF
vector, scaled by the block's weight, and the five are glued side by side into
one long vector (``hstack``). After scaling the long vector to unit length, the
cosine of two movies is a weighted blend of how similar they are block by block:

    plot words   (overview + tagline)     weight 1.0
    keywords     (TMDB plot keywords)     weight 1.0
    genres                                weight 0.5
    director                              weight 0.6
    top cast                              weight 0.5
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .preprocess import name_token, name_tokens, split_names, tokenize_text


@dataclass(frozen=True)
class BlockSpec:
    name: str
    weight: float
    min_df: int  # ignore terms that appear in fewer than min_df movies


BLOCKS: tuple[BlockSpec, ...] = (
    BlockSpec("overview", 1.0, 2),
    BlockSpec("keywords", 1.0, 2),
    BlockSpec("genres", 0.5, 1),
    BlockSpec("director", 0.6, 2),
    BlockSpec("cast", 0.5, 2),
)
BLOCK_NAMES = tuple(b.name for b in BLOCKS)

# TMDB keywords that describe the release, not the story. They would make
# unrelated films look alike ("both have a post-credits scene").
NOISE_KEYWORDS = frozenset({
    "duringcreditsstinger", "aftercreditsstinger", "imax", "3d", "woman director",
    "based on comic", "based on novel",
})


@dataclass
class MovieMeta:
    """Descriptive data for a movie that is not (or may not be) in the catalog."""

    imdb_id: str
    title: str = ""
    year: str = ""
    genres: list[str] = field(default_factory=list)
    overview: str = ""
    director: list[str] = field(default_factory=list)
    cast: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)


def empty_tokens() -> dict[str, list[str]]:
    return {name: [] for name in BLOCK_NAMES}


def tokens_for_parts(*, overview: str = "", keywords: list[str] | None = None,
                     genres: list[str] | None = None, director: list[str] | None = None,
                     cast: list[str] | None = None) -> dict[str, list[str]]:
    keyword_tokens: list[str] = []
    for keyword in keywords or []:
        if keyword.strip().lower() in NOISE_KEYWORDS:
            continue
        keyword_tokens.extend(tokenize_text(keyword))
    return {
        "overview": tokenize_text(overview),
        "keywords": keyword_tokens,
        "genres": name_tokens(genres or []),
        "director": name_tokens(director or []),
        "cast": name_tokens(cast or []),
    }


def tokens_from_catalog_row(row) -> dict[str, list[str]]:
    """``row`` is a catalog record with the pipe-separated text columns."""
    return tokens_for_parts(
        overview=f"{row.overview} {row.tagline}",
        keywords=split_names(row.keywords),
        genres=split_names(row.genres),
        director=split_names(row.director),
        cast=split_names(row.cast),
    )


def tokens_from_meta(meta: MovieMeta) -> dict[str, list[str]]:
    return tokens_for_parts(
        overview=meta.overview, keywords=meta.keywords, genres=meta.genres,
        director=meta.director, cast=meta.cast,
    )


# ---------------------------------------------------------------- OMDb -> meta
# OMDb and TMDB name a few genres differently. Genres with no sensible
# counterpart (Sport, Short, Reality-TV ...) are dropped.
OMDB_GENRE_MAP = {
    "sci-fi": "Science Fiction",
    "musical": "Music",
    "biography": "History",
    "film-noir": "Crime",
    "news": "Documentary",
}
KNOWN_GENRES = {
    "action", "adventure", "animation", "comedy", "crime", "documentary", "drama",
    "family", "fantasy", "history", "horror", "music", "mystery", "romance",
    "science fiction", "thriller", "war", "western",
}


def _omdb_list(value) -> list[str]:
    if not value or str(value).strip().upper() == "N/A":
        return []
    out = []
    for part in str(value).split(","):
        part = part.split("(")[0].strip()  # "Jane Doe (co-director)" -> "Jane Doe"
        if part:
            out.append(part)
    return out


def map_omdb_genres(value) -> list[str]:
    genres = []
    for raw in _omdb_list(value):
        key = raw.lower()
        mapped = OMDB_GENRE_MAP.get(key, raw)
        if mapped.lower() in KNOWN_GENRES and mapped not in genres:
            genres.append(mapped)
    return genres


def meta_from_omdb(payload: dict) -> MovieMeta | None:
    """Convert an OMDb ``i=`` response into MovieMeta (None if it is an error)."""
    if not payload or payload.get("Response") == "False" or not payload.get("imdbID"):
        return None
    plot = payload.get("Plot", "")
    return MovieMeta(
        imdb_id=payload["imdbID"],
        title=payload.get("Title", ""),
        year=str(payload.get("Year", "")),
        genres=map_omdb_genres(payload.get("Genre")),
        overview="" if str(plot).strip().upper() == "N/A" else str(plot),
        director=_omdb_list(payload.get("Director")),
        cast=_omdb_list(payload.get("Actors"))[:5],
    )


__all__ = [
    "BLOCKS", "BLOCK_NAMES", "BlockSpec", "MovieMeta", "empty_tokens", "meta_from_omdb",
    "name_token", "map_omdb_genres", "tokens_for_parts", "tokens_from_catalog_row",
    "tokens_from_meta",
]
