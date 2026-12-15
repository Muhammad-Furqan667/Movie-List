from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import DEFAULT_CATALOG, Settings
from app.main import create_app
from app.ml.engine import Recommender
from app.omdb_client import OmdbClient

FIXTURES = Path(__file__).parent / "fixtures"
TEST_KEY = "test-key-123"


@pytest.fixture(scope="session")
def omdb_data() -> dict:
    return json.loads((FIXTURES / "omdb.json").read_text())


@pytest.fixture(scope="session")
def recommender() -> Recommender:
    """The real catalog (15k movies): relevance tests must run on real data."""
    if not DEFAULT_CATALOG.exists():
        pytest.skip("catalog.csv.gz missing: run scripts/build_catalog.py first")
    return Recommender.from_csv(DEFAULT_CATALOG)


class FakeOmdb:
    """httpx transport that answers like OMDb, from the captured fixtures."""

    def __init__(self, data: dict):
        self.data = data
        self.requests: list[httpx.Request] = []
        self.mode = "ok"   # ok | invalid_key | limit | down | timeout | server_error | garbage

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.mode == "down":
            raise httpx.ConnectError("boom")
        if self.mode == "timeout":
            raise httpx.ReadTimeout("slow")
        if self.mode == "invalid_key":
            return httpx.Response(401, json=self.data["error_invalid_key"])
        if self.mode == "limit":
            return httpx.Response(401, json={"Response": "False", "Error": "Request limit reached!"})
        if self.mode == "server_error":
            return httpx.Response(503, json={"Response": "False", "Error": "Service unavailable"})
        if self.mode == "garbage":
            return httpx.Response(200, text="<html>not json</html>")
        params = request.url.params
        if "i" in params:
            return httpx.Response(200, json=self.data["details"].get(
                params["i"], {"Response": "False", "Error": "Incorrect IMDb ID."}))
        query = params.get("s", "").lower()
        if "inception" in query:
            return httpx.Response(200, json=self.data["search_inception"])
        if "batman" in query:
            return httpx.Response(200, json=self.data["search_batman"])
        return httpx.Response(200, json=self.data["search_notfound"])

    @property
    def upstream_params(self) -> list[dict]:
        return [dict(r.url.params) for r in self.requests]


@pytest.fixture
def fake_omdb(omdb_data) -> FakeOmdb:
    return FakeOmdb(omdb_data)


@pytest.fixture
def make_client(recommender, fake_omdb):
    clients: list[TestClient] = []

    def factory(api_key: str = TEST_KEY) -> TestClient:
        settings = Settings(omdb_api_key=api_key, cors_origins=("http://localhost:3000",))
        omdb = OmdbClient(api_key, "https://omdb.test/", timeout=2, cache_ttl=60,
                          transport=httpx.MockTransport(fake_omdb))
        client = TestClient(create_app(settings, omdb, recommender))
        client.__enter__()
        clients.append(client)
        return client

    yield factory
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def client(make_client) -> TestClient:
    return make_client()
