"""The recommendation engine: content-based filtering with TF-IDF + cosine similarity.

Pipeline
    1. every catalog movie -> five token blocks (``features.py``)
    2. each block -> TF-IDF vectors (``tfidf.py``), scaled by the block weight
    3. blocks are joined side by side and every row is scaled to length 1
       => matrix X, shape (n_movies x n_features), one row per movie
    4. recommendations = cosine of a query vector against all rows of X
       (a single sparse matrix multiplication, ``similarity.cosine_scores``)

Three kinds of query
    * a movie in the catalog           -> its own row of X
    * a movie outside the catalog      -> its OMDb details are tokenised and
      projected into the same feature space ("cold start" for new releases)
    * a user profile                   -> weighted sum of the vectors of the
      movies the user rated (Rocchio style) plus their favourite genres
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse

from .features import (
    BLOCKS,
    BLOCK_NAMES,
    BlockSpec,
    MovieMeta,
    empty_tokens,
    tokens_for_parts,
    tokens_from_catalog_row,
    tokens_from_meta,
)
from .preprocess import name_token, split_names
from .similarity import cosine_scores, l2_normalize_rows, top_k_indices
from .tfidf import TfidfVectorizer

POSTER_BASE = "https://image.tmdb.org/t/p/w342"
NEUTRAL_RATING = 5.5       # ratings above pull recommendations toward a movie, below push away
GENRE_BOOST = 0.3          # bonus (in cosine units) for a popular movie that matches ALL favourite genres
MIN_REASON_SIMILARITY = 0.08
# Small nudge toward well-rated, widely-voted movies so that an obscure film that only
# shares a couple of rare keywords does not outrank a clearly related, well-known one.
DEFAULT_QUALITY_WEIGHT = 0.05
MIN_THEME_IDF = 4.0        # only call a keyword a "shared theme" if it is rare enough (~<5% of movies)

# A raw cosine of 0.33 is the 75th percentile of the *best* match of 400 random
# catalog movies (measured with backend/scripts/calibrate_match.py). It is shown
# as "100% match" so scores are readable: a typical best match lands around 80%,
# a typical 5th match around 60%. See tests/test_engine.py for the guard.
MATCH_REFERENCE_SCORE = 0.33
HIDDEN_GENRES = {"foreign", "tv movie"}  # not useful as taste choices


def match_percent(score: float | None, reference: float = MATCH_REFERENCE_SCORE) -> int | None:
    """Cosine similarity rescaled to a friendlier 1-99 scale (see MATCH_REFERENCE_SCORE)."""
    if score is None:
        return None
    return int(max(1, min(99, round(100.0 * score / reference))))


def label_for_percent(percent: int | None) -> str | None:
    if percent is None:
        return None
    if percent >= 75:
        return "Great match"
    if percent >= 50:
        return "Good match"
    return "Worth a look"


@dataclass
class RatedItem:
    """One movie the user rated. ``meta`` is used when it is not in the catalog."""

    imdb_id: str
    rating: float
    meta: MovieMeta | None = None


@dataclass
class Recommendation:
    index: int
    score: float | None          # cosine similarity in [0, 1]; None for popularity lists
    reasons: list[str] = field(default_factory=list)
    percent: int | None = None   # friendly 1-99 match figure shown to the user


@dataclass
class ProfileResult:
    strategy: str                # "personalized" | "genres_popular" | "popular"
    items: list[Recommendation]


@dataclass
class _QueryInfo:
    """What we know about the query movie; used to explain *why* a result matches."""

    title: str
    genres: list[str]
    director_tokens: set[str]
    cast_tokens: set[str]
    theme_tokens: set[str]


class Recommender:
    def __init__(self, catalog: pd.DataFrame, quality_weight: float = DEFAULT_QUALITY_WEIGHT,
                 blocks: tuple[BlockSpec, ...] = BLOCKS):
        df = catalog.fillna("").reset_index(drop=True)
        self.df = df
        self.blocks = blocks
        self.quality_weight = quality_weight
        self.imdb_ids: list[str] = df["imdb_id"].tolist()
        self.index_of: dict[str, int] = {m: i for i, m in enumerate(self.imdb_ids)}

        self._genres = [split_names(g) for g in df["genres"]]
        self._genre_sets = [{g.lower() for g in gs} for gs in self._genres]
        self._directors = [split_names(d) for d in df["director"]]
        self._cast = [split_names(c) for c in df["cast"]]

        token_docs = [tokens_from_catalog_row(row) for row in df.itertuples(index=False)]
        self._token_docs = token_docs
        self._vectorizers: dict[str, TfidfVectorizer] = {}
        parts = []
        for spec in self.blocks:
            vec = TfidfVectorizer(min_df=spec.min_df)
            block = vec.fit_transform([doc[spec.name] for doc in token_docs])
            self._vectorizers[spec.name] = vec
            parts.append(block * spec.weight)
        self.X: sparse.csr_matrix = l2_normalize_rows(sparse.hstack(parts, format="csr"))

        self.quality = self._quality_scores(df)
        self._genre_names = self._collect_genres()

    # ------------------------------------------------------------- loading
    @classmethod
    def from_csv(cls, path: str | Path, quality_weight: float = DEFAULT_QUALITY_WEIGHT,
                 blocks: tuple[BlockSpec, ...] = BLOCKS) -> "Recommender":
        df = pd.read_csv(path, keep_default_na=False, dtype={"year": str})
        return cls(df, quality_weight=quality_weight, blocks=blocks)

    # ----------------------------------------------------------- small info
    @property
    def n_movies(self) -> int:
        return len(self.imdb_ids)

    @property
    def n_features(self) -> int:
        return self.X.shape[1]

    def has(self, imdb_id: str) -> bool:
        return imdb_id in self.index_of

    def genres(self) -> list[str]:
        return list(self._genre_names)

    def _collect_genres(self) -> list[str]:
        counts: dict[str, int] = {}
        for genre_list in self._genres:
            for g in genre_list:
                counts[g] = counts.get(g, 0) + 1
        return sorted(g for g in counts if g.lower() not in HIDDEN_GENRES)

    @staticmethod
    def _quality_scores(df: pd.DataFrame) -> np.ndarray:
        """IMDb-style weighted rating, converted to a 0..1 percentile.

        WR = v/(v+m) * R + m/(v+m) * C   (R: movie rating, v: its votes,
        C: mean rating of all movies, m: votes needed to be taken seriously)
        so a 9.0 from 30 voters does not outrank an 8.4 from 10,000 voters.
        """
        votes = pd.to_numeric(df["vote_count"], errors="coerce").fillna(0.0)
        rating = pd.to_numeric(df["vote_average"], errors="coerce").fillna(0.0)
        c = float(rating.mean())
        m = float(votes.quantile(0.90))
        wr = votes / (votes + m) * rating + m / (votes + m) * c
        return wr.rank(pct=True).to_numpy()

    # ------------------------------------------------------------- encoding
    def encode(self, token_docs: list[dict[str, list[str]]]) -> sparse.csr_matrix:
        """Project token documents into the catalog's feature space (unit-length rows)."""
        parts = [
            self._vectorizers[spec.name].transform([d[spec.name] for d in token_docs]) * spec.weight
            for spec in self.blocks
        ]
        return l2_normalize_rows(sparse.hstack(parts, format="csr"))

    def encode_meta(self, meta: MovieMeta) -> sparse.csr_matrix:
        return self.encode([tokens_from_meta(meta)])

    # ----------------------------------------------------- A: similar movies
    def similar_to_id(self, imdb_id: str, limit: int = 8) -> list[Recommendation]:
        i = self.index_of[imdb_id]
        info = self._info_for_index(i)
        return self._rank(self.X[i], limit, exclude={i}, info=info)

    def similar_to_meta(self, meta: MovieMeta, limit: int = 8) -> list[Recommendation]:
        exclude = {self.index_of[meta.imdb_id]} if meta.imdb_id in self.index_of else set()
        return self._rank(self.encode_meta(meta), limit, exclude=exclude,
                          info=self._info_for_meta(meta))

    def _rank(self, query: sparse.csr_matrix, limit: int, exclude: set[int],
              info: _QueryInfo | None) -> list[Recommendation]:
        scores = cosine_scores(self.X, query)
        ranking = scores + self.quality_weight * self.quality
        picks = top_k_indices(ranking, limit, exclude)
        # `score` is the pure cosine similarity; the match % is computed from the same
        # blended value that orders the list, so the percentages never go up and down.
        return [
            Recommendation(int(i), float(scores[i]),
                           self._similar_reasons(info, int(i)) if info else [],
                           match_percent(float(ranking[i])))
            for i in picks
        ]

    # ------------------------------------------------- B: user preferences
    def recommend_for_profile(self, rated: list[RatedItem], genres: list[str],
                              exclude_ids: set[str] | None = None,
                              limit: int = 10) -> ProfileResult:
        exclude_ids = set(exclude_ids or ()) | {r.imdb_id for r in rated}
        exclude = {self.index_of[m] for m in exclude_ids if m in self.index_of}
        wanted = self._resolve_genres(genres)

        liked = self._rated_vectors(rated)  # [(weight, 1xd vector, title)]
        positive = [(w, v, t) for (w, v, t) in liked if w > 0]

        if positive:
            profile = sparse.csr_matrix((1, self.n_features))
            total = sum(abs(w) for w, _, _ in liked)
            for weight, vector, _ in liked:
                profile = profile + vector * (weight / total)
            return ProfileResult("personalized",
                                 self._rank_profile(profile, limit, exclude, positive, wanted))

        if wanted:
            return ProfileResult("genres_popular", self.popular(wanted, limit, exclude))
        return ProfileResult("popular", self.popular([], limit, exclude))

    def _rated_vectors(self, rated: list[RatedItem]):
        out = []
        for item in rated:
            weight = (float(item.rating) - NEUTRAL_RATING) / (10.0 - NEUTRAL_RATING)
            weight = max(-1.0, min(1.0, weight))
            if item.imdb_id in self.index_of:
                i = self.index_of[item.imdb_id]
                out.append((weight, self.X[i], self.df.at[i, "title"]))
            elif item.meta is not None:
                out.append((weight, self.encode_meta(item.meta), item.meta.title))
        return out

    def _rank_profile(self, profile, limit, exclude, positive, wanted) -> list[Recommendation]:
        cosine = np.clip(cosine_scores(self.X, profile), 0.0, None)
        wanted_lower = {g.lower() for g in wanted}
        if wanted_lower:
            matched = np.array([len(wanted_lower & gs) / len(wanted_lower)
                                for gs in self._genre_sets])
            bonus = GENRE_BOOST * matched * (0.5 + 0.5 * self.quality)
        else:
            bonus = np.zeros_like(cosine)
        scores = cosine + bonus          # taste score = content similarity + genre bonus
        ranking = scores + self.quality_weight * self.quality
        picks = top_k_indices(ranking, limit, exclude)
        liked_matrix = sparse.vstack([v for _, v, _ in positive], format="csr")
        titles = [t for _, _, t in positive]
        scale = MATCH_REFERENCE_SCORE + (GENRE_BOOST if wanted_lower else 0.0)
        results = []
        for i in picks:
            i = int(i)
            reasons = []
            sims = np.asarray((liked_matrix @ self.X[i].T).todense()).ravel()
            best = int(np.argmax(sims))
            if sims[best] >= MIN_REASON_SIMILARITY and titles[best]:
                reasons.append(f"Because you liked {titles[best]}")
            overlap = [g for g in self._genres[i] if g.lower() in wanted_lower]
            if overlap:
                reasons.append("Matches your favourite genres: " + ", ".join(overlap))
            taste = float(min(scores[i], 1.0))
            results.append(Recommendation(i, taste, reasons[:3],
                                          match_percent(float(ranking[i]), scale)))
        return results

    # ------------------------------------------------------- cold-start list
    def popular(self, genres: list[str], limit: int = 10,
                exclude: set[int] | None = None) -> list[Recommendation]:
        """Well-rated, well-voted movies, optionally restricted to favourite genres."""
        wanted = {g.lower() for g in self._resolve_genres(genres)}
        if wanted:
            matched = np.array([len(wanted & gs) / len(wanted) for gs in self._genre_sets])
            ranking = 0.6 * matched + 0.4 * self.quality
            ranking = np.where(matched > 0, ranking, -np.inf)
        else:
            ranking = self.quality.copy()
        picks = top_k_indices(ranking, limit, exclude or ())
        results = []
        for i in picks:
            i = int(i)
            if wanted:
                hit = [g for g in self._genres[i] if g.lower() in wanted]
                reasons = ["Popular in " + ", ".join(hit)]
            else:
                reasons = ["Highly rated by viewers"]
            results.append(Recommendation(i, None, reasons))
        return results

    def _resolve_genres(self, genres: list[str]) -> list[str]:
        known = {g.lower(): g for g in self._genre_names}
        out = []
        for genre in genres or []:
            canonical = known.get(str(genre).strip().lower())
            if canonical and canonical not in out:
                out.append(canonical)
        return out

    # --------------------------------------------------------------- reasons
    def _info_for_index(self, i: int) -> _QueryInfo:
        doc = self._token_docs[i]
        return _QueryInfo(
            title=str(self.df.at[i, "title"]),
            genres=self._genres[i],
            director_tokens=set(doc["director"]),
            cast_tokens=set(doc["cast"]),
            theme_tokens=set(doc["keywords"]) | set(doc["overview"]),
        )

    def _info_for_meta(self, meta: MovieMeta) -> _QueryInfo:
        doc = tokens_from_meta(meta)
        return _QueryInfo(
            title=meta.title,
            genres=meta.genres,
            director_tokens=set(doc["director"]),
            cast_tokens=set(doc["cast"]),
            theme_tokens=set(doc["keywords"]) | set(doc["overview"]),
        )

    def _similar_reasons(self, info: _QueryInfo, i: int) -> list[str]:
        reasons = []
        doc = self._token_docs[i]

        shared_directors = [d for d in self._directors[i] if name_token(d) in info.director_tokens]
        if shared_directors:
            reasons.append("Same director: " + ", ".join(shared_directors))

        shared_cast = [c for c in self._cast[i] if name_token(c) in info.cast_tokens]
        if shared_cast:
            reasons.append("Also stars " + ", ".join(shared_cast[:2]))

        idf = self._vectorizers["keywords"]
        shared_themes = [t for t in set(doc["keywords"]) & info.theme_tokens
                         if t in idf.vocabulary_ and idf.idf_[idf.vocabulary_[t]] >= MIN_THEME_IDF]
        shared_themes.sort(key=lambda t: -idf.idf_[idf.vocabulary_[t]])
        if shared_themes:
            reasons.append("Similar themes: " + ", ".join(shared_themes[:3]))

        query_genres = {g.lower() for g in info.genres}
        shared_genres = [g for g in self._genres[i] if g.lower() in query_genres]
        if shared_genres:
            reasons.append("Shared genres: " + ", ".join(shared_genres[:3]))
        return reasons[:3]

    # --------------------------------------------------------------- output
    def describe(self, rec: Recommendation) -> dict:
        row = self.df.iloc[rec.index]
        poster = str(row["poster_path"])
        overview = str(row["overview"]).strip()
        if len(overview) > 180:
            overview = overview[:177].rsplit(" ", 1)[0] + "..."
        vote_average = pd.to_numeric(row["vote_average"], errors="coerce")
        year = str(row["year"]).split(".")[0]
        return {
            "imdbID": str(row["imdb_id"]),
            "title": str(row["title"]),
            "year": year or None,
            "poster": f"{POSTER_BASE}{poster}" if poster else None,
            "rating": None if pd.isna(vote_average) else round(float(vote_average), 1),
            "overview": overview,
            "genres": self._genres[rec.index],
            "similarity": None if rec.score is None else round(rec.score, 4),
            "matchPercent": rec.percent,
            "matchLabel": label_for_percent(rec.percent),
            "reasons": rec.reasons,
        }


__all__ = ["Recommender", "RatedItem", "Recommendation", "ProfileResult", "BLOCK_NAMES"]
