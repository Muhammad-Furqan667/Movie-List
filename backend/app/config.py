"""Runtime settings, read from environment variables (and backend/.env if present)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from app.ml.engine import DEFAULT_QUALITY_WEIGHT

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CATALOG = BACKEND_DIR / "data" / "catalog.csv.gz"


@dataclass(frozen=True)
class Settings:
    omdb_api_key: str = ""
    omdb_base_url: str = "https://www.omdbapi.com/"
    omdb_timeout: float = 8.0
    omdb_cache_ttl: int = 3600            # seconds
    catalog_path: Path = DEFAULT_CATALOG
    cors_origins: tuple[str, ...] = ("http://localhost:3000",)
    quality_weight: float = DEFAULT_QUALITY_WEIGHT

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv(BACKEND_DIR / ".env")
        origins = os.environ.get("CORS_ORIGINS", "http://localhost:3000")
        return cls(
            omdb_api_key=os.environ.get("OMDB_API_KEY", "").strip(),
            omdb_base_url=os.environ.get("OMDB_BASE_URL", cls.omdb_base_url),
            omdb_timeout=float(os.environ.get("OMDB_TIMEOUT", cls.omdb_timeout)),
            omdb_cache_ttl=int(os.environ.get("OMDB_CACHE_TTL", cls.omdb_cache_ttl)),
            catalog_path=Path(os.environ.get("CATALOG_PATH", DEFAULT_CATALOG)),
            cors_origins=tuple(o.strip() for o in origins.split(",") if o.strip()),
            quality_weight=float(os.environ.get("QUALITY_WEIGHT", cls.quality_weight)),
        )
