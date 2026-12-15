"""Request and response models (they also generate the /docs page)."""

from __future__ import annotations

from pydantic import BaseModel, Field

IMDB_ID_PATTERN = r"^tt\d{7,9}$"


class RatedMovie(BaseModel):
    imdbID: str = Field(pattern=IMDB_ID_PATTERN)
    rating: float = Field(ge=1, le=10)


class ForYouRequest(BaseModel):
    genres: list[str] = Field(default_factory=list, max_length=20)
    ratings: list[RatedMovie] = Field(default_factory=list, max_length=300)
    exclude: list[str] = Field(default_factory=list, max_length=600)
    limit: int = Field(default=10, ge=1, le=20)


class RecommendedMovie(BaseModel):
    imdbID: str
    title: str
    year: str | None = None
    poster: str | None = None
    rating: float | None = None
    overview: str = ""
    genres: list[str] = Field(default_factory=list)
    similarity: float | None = None
    matchPercent: int | None = None
    matchLabel: str | None = None
    reasons: list[str] = Field(default_factory=list)


class SimilarResponse(BaseModel):
    imdbID: str
    source: str  # "catalog" (movie is in the dataset) or "details" (built from OMDb details)
    movies: list[RecommendedMovie]


class ForYouResponse(BaseModel):
    strategy: str  # "personalized" | "genres_popular" | "popular"
    movies: list[RecommendedMovie]


class GenresResponse(BaseModel):
    genres: list[str]
