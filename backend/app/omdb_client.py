"""Small async client for the OMDb API.

Why the backend talks to OMDb instead of the browser:
  * the API key stays on the server and never ships in the JavaScript bundle;
  * answers are cached, so repeated searches/details do not burn the daily quota;
  * OMDb's quirks (HTTP 401 for both "bad key" and "daily limit", HTTP 200 for
    "not found") are turned into clear, typed errors.

The key is sent as a query parameter, so it must never be logged: the httpx
logger is silenced and exceptions are reported by class name only.
"""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from .errors import ApiError

log = logging.getLogger("movielist.omdb")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

MAX_CACHE_ENTRIES = 1000


class TtlCache:
    """Tiny in-memory cache with per-entry expiry (good enough for one process)."""

    def __init__(self, ttl: int, max_entries: int = MAX_CACHE_ENTRIES):
        self.ttl = ttl
        self.max_entries = max_entries
        self._data: dict[Any, tuple[float, Any]] = {}

    def get(self, key):
        item = self._data.get(key)
        if item is None:
            return None
        expires, value = item
        if expires < time.monotonic():
            del self._data[key]
            return None
        return value

    def set(self, key, value) -> None:
        if self.ttl <= 0:
            return
        if len(self._data) >= self.max_entries:
            now = time.monotonic()
            for k in [k for k, (exp, _) in self._data.items() if exp < now]:
                del self._data[k]
            if len(self._data) >= self.max_entries:  # still full: drop the oldest
                del self._data[next(iter(self._data))]
        self._data[key] = (time.monotonic() + self.ttl, value)


class OmdbClient:
    def __init__(self, api_key: str, base_url: str = "https://www.omdbapi.com/",
                 timeout: float = 8.0, cache_ttl: int = 3600,
                 transport: httpx.AsyncBaseTransport | None = None):
        self.api_key = api_key
        self.base_url = base_url
        self.cache = TtlCache(cache_ttl)
        self._http = httpx.AsyncClient(timeout=timeout, transport=transport)

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    async def aclose(self) -> None:
        await self._http.aclose()

    # ----------------------------------------------------------- public API
    async def search(self, query: str, page: int = 1, type_: str = "movie") -> dict:
        params = {"s": query, "page": page}
        if type_:
            params["type"] = type_
        return await self._get(params)

    async def get_movie(self, imdb_id: str, plot: str = "short") -> dict:
        return await self._get({"i": imdb_id, "plot": plot})

    # -------------------------------------------------------------- internals
    async def _get(self, params: dict) -> dict:
        if not self.configured:
            raise ApiError(503, "omdb_not_configured",
                           "The movie service is not configured (OMDB_API_KEY is missing).")
        cache_key = tuple(sorted(params.items()))
        cached = self.cache.get(cache_key)
        if cached is not None:
            return cached

        try:
            response = await self._http.get(self.base_url, params={**params, "apikey": self.api_key})
        except httpx.TimeoutException:
            raise ApiError(504, "upstream_timeout", "The movie service took too long to answer.") from None
        except httpx.HTTPError as exc:
            log.warning("OMDb request failed: %s", type(exc).__name__)
            raise ApiError(502, "upstream_unavailable", "The movie service is not reachable right now.") from None

        try:
            data = response.json()
        except ValueError:
            raise ApiError(502, "upstream_bad_response", "The movie service sent an unreadable answer.") from None

        message = str(data.get("Error", "")) if isinstance(data, dict) else ""
        if response.status_code == 401 or "api key" in message.lower() or "limit" in message.lower():
            if "limit" in message.lower():
                raise ApiError(429, "rate_limited",
                               "The daily movie-search limit has been reached. Please try again later.")
            log.error("OMDb rejected the configured API key")
            raise ApiError(502, "upstream_auth", "The movie service rejected our API key.")
        if response.status_code >= 500:
            raise ApiError(502, "upstream_unavailable", "The movie service is having problems right now.")
        if not isinstance(data, dict):
            raise ApiError(502, "upstream_bad_response", "The movie service sent an unexpected answer.")

        # "Movie not found!" / "Too many results." come back as HTTP 200 with
        # Response == "False". They are valid answers, so pass them through (and cache them).
        self.cache.set(cache_key, data)
        return data
