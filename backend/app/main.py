"""FastAPI application: OMDb proxy + recommendation endpoints.

Run from the backend/ folder:
    uvicorn app.main:app --reload --port 8000
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import Settings
from .errors import ApiError
from .ml.engine import RatedItem, Recommender
from .ml.features import MovieMeta, meta_from_omdb
from .omdb_client import OmdbClient
from .schemas import (
    IMDB_ID_PATTERN,
    ForYouRequest,
    ForYouResponse,
    GenresResponse,
    SimilarResponse,
)

log = logging.getLogger("movielist")
MAX_COLD_LOOKUPS = 5   # unknown rated movies resolved through OMDb per request


def create_app(settings: Settings | None = None,
               omdb: OmdbClient | None = None,
               recommender: Recommender | None = None) -> FastAPI:
    """App factory. Tests pass in a fake OMDb client and a small recommender."""
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.recommender = recommender or Recommender.from_csv(
            settings.catalog_path, quality_weight=settings.quality_weight)
        app.state.omdb = omdb or OmdbClient(
            settings.omdb_api_key, settings.omdb_base_url,
            settings.omdb_timeout, settings.omdb_cache_ttl)
        if not app.state.omdb.configured:
            log.warning("OMDB_API_KEY is not set: search and details will return 503.")
        log.info("Catalog ready: %d movies", app.state.recommender.n_movies)
        yield
        await app.state.omdb.aclose()

    app = FastAPI(title="Movie List API", version="1.0.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware, allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST"], allow_headers=["Content-Type"],
    )

    # ------------------------------------------------------------ errors
    @app.exception_handler(ApiError)
    async def api_error_handler(_: Request, exc: ApiError):
        return JSONResponse(exc.body(), status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", []) if p != "body")
        message = f"Invalid request ({where}): {first.get('msg', 'bad value')}"
        return JSONResponse(ApiError(422, "invalid_request", message).body(), status_code=422)

    # ----------------------------------------------------------- helpers
    def engine(request: Request) -> Recommender:
        return request.app.state.recommender

    def client(request: Request) -> OmdbClient:
        return request.app.state.omdb

    async def meta_for(omdb_client: OmdbClient, imdb_id: str) -> MovieMeta:
        payload = await omdb_client.get_movie(imdb_id, plot="full")
        meta = meta_from_omdb(payload)
        if meta is None:
            raise ApiError(404, "movie_not_found", "That movie could not be found.")
        return meta

    # ------------------------------------------------------------ routes
    @app.get("/api/health")
    async def health(request: Request):
        rec, omdb_client = engine(request), client(request)
        return {"status": "ok", "catalogSize": rec.n_movies, "features": rec.n_features,
                "omdbConfigured": omdb_client.configured}

    @app.get("/api/genres", response_model=GenresResponse)
    async def genres(request: Request):
        return {"genres": engine(request).genres()}

    @app.get("/api/omdb/search")
    async def omdb_search(request: Request,
                          s: str = Query(min_length=1, max_length=100),
                          page: int = Query(default=1, ge=1, le=100),
                          type: str = Query(default="movie", pattern="^(movie|series|episode)?$")):
        return await client(request).search(s.strip(), page, type)

    @app.get("/api/omdb/movie/{imdb_id}")
    async def omdb_movie(request: Request, imdb_id: str = Path(pattern=IMDB_ID_PATTERN)):
        return await client(request).get_movie(imdb_id)

    @app.get("/api/recommendations/similar/{imdb_id}", response_model=SimilarResponse)
    async def similar(request: Request,
                      imdb_id: str = Path(pattern=IMDB_ID_PATTERN),
                      limit: int = Query(default=8, ge=1, le=20)):
        rec = engine(request)
        if rec.has(imdb_id):
            source, results = "catalog", rec.similar_to_id(imdb_id, limit)
        else:
            # Newer or rarer movie that is not in the dataset: describe it with
            # its OMDb details and project it into the same feature space.
            meta = await meta_for(client(request), imdb_id)
            source, results = "details", rec.similar_to_meta(meta, limit)
        return {"imdbID": imdb_id, "source": source,
                "movies": [rec.describe(r) for r in results]}

    @app.post("/api/recommendations/for-you", response_model=ForYouResponse)
    async def for_you(request: Request, body: ForYouRequest):
        rec, omdb_client = engine(request), client(request)

        # Ratings are de-duplicated (last one wins) and unknown movies are
        # looked up through OMDb, a few at a time, so the quota is protected.
        latest = {r.imdbID: r.rating for r in body.ratings}
        unknown = [m for m in latest if not rec.has(m)][:MAX_COLD_LOOKUPS]

        async def lookup(imdb_id: str) -> MovieMeta | None:
            try:
                return await meta_for(omdb_client, imdb_id)
            except ApiError:
                return None   # a missing detail must not break the whole list

        metas = dict(zip(unknown, await asyncio.gather(*(lookup(m) for m in unknown))))
        rated = [RatedItem(m, rating, metas.get(m)) for m, rating in latest.items()]

        result = rec.recommend_for_profile(rated, body.genres, set(body.exclude), body.limit)
        return {"strategy": result.strategy,
                "movies": [rec.describe(r) for r in result.items]}

    return app


app = create_app()
