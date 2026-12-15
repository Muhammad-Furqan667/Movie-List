"""Write the JSON fixtures used by the React tests (src/tests/fixtures/api.json).

The recommendation answers come from the real recommender running on the real
catalog (through the FastAPI test client); the OMDb answers are the captured
real responses in backend/tests/fixtures/omdb.json. Nothing is hand-written.

Run from the backend folder:  python scripts/export_frontend_fixtures.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from fastapi.testclient import TestClient  # noqa: E402

from app.config import DEFAULT_CATALOG, Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.ml.engine import Recommender  # noqa: E402
from app.omdb_client import OmdbClient  # noqa: E402
from tests.conftest import FIXTURES, FakeOmdb  # noqa: E402

import httpx  # noqa: E402

OUT = BACKEND.parent / "src" / "tests" / "fixtures" / "api.json"


def main() -> None:
    omdb_data = json.loads((FIXTURES / "omdb.json").read_text())
    fake = FakeOmdb(omdb_data)
    settings = Settings(omdb_api_key="fixture-key", cors_origins=("http://localhost:3000",))
    omdb = OmdbClient("fixture-key", "https://omdb.test/", timeout=2, cache_ttl=60,
                      transport=httpx.MockTransport(fake))
    recommender = Recommender.from_csv(DEFAULT_CATALOG)
    app = create_app(settings, omdb, recommender)

    with TestClient(app) as client:
        genres = client.get("/api/genres").json()
        similar = client.get("/api/recommendations/similar/tt1375666?limit=8").json()
        popular = client.post("/api/recommendations/for-you",
                              json={"genres": [], "ratings": [], "exclude": [], "limit": 10}).json()
        by_genre = client.post("/api/recommendations/for-you",
                               json={"genres": ["Science Fiction"], "ratings": [], "exclude": [], "limit": 10}).json()
        personal = client.post("/api/recommendations/for-you",
                               json={"genres": [], "ratings": [{"imdbID": "tt0468569", "rating": 10}],
                                     "exclude": ["tt0468569"], "limit": 10}).json()

    fixtures = {
        "omdb": omdb_data,
        "genres": genres,
        "similar_inception": similar,
        "for_you_popular": popular,
        "for_you_science_fiction": by_genre,
        "for_you_after_dark_knight": personal,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(fixtures, indent=1, ensure_ascii=False))
    print("wrote", OUT, OUT.stat().st_size, "bytes")
    print("similar:", [m["title"] for m in similar["movies"]])
    print("popular:", popular["strategy"], [m["title"] for m in popular["movies"]][:4])
    print("sci-fi:", by_genre["strategy"], [m["title"] for m in by_genre["movies"]][:4])
    print("personal:", personal["strategy"], [m["title"] for m in personal["movies"]][:4])


if __name__ == "__main__":
    main()
