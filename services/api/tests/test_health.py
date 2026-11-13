"""Tests for the health endpoints."""

import os

import pytest
from fastapi.testclient import TestClient

from coreops_api.config import Settings
from coreops_api.main import create_app

# Nothing listens on port 1, so connecting fails fast and deterministically.
UNREACHABLE_DB = "postgresql+psycopg://nobody:nothing@127.0.0.1:1/none"


def make_client(database_url: str = UNREACHABLE_DB) -> TestClient:
    return TestClient(create_app(Settings(database_url=database_url)))


def test_health_returns_ok() -> None:
    response = make_client().get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_db_returns_503_when_db_unreachable() -> None:
    response = make_client().get("/health/db")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


@pytest.mark.skipif(
    "TEST_DATABASE_URL" not in os.environ,
    reason="needs a running Postgres; set TEST_DATABASE_URL (CI always does)",
)
def test_health_db_returns_ok_with_real_db() -> None:
    response = make_client(os.environ["TEST_DATABASE_URL"]).get("/health/db")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_cors_allows_configured_web_origin() -> None:
    client = TestClient(
        create_app(Settings(database_url=UNREACHABLE_DB, cors_origins="http://localhost:3001"))
    )
    response = client.get("/health", headers={"Origin": "http://localhost:3001"})
    assert response.headers["access-control-allow-origin"] == "http://localhost:3001"


def test_cors_origin_list_parses_comma_separated_values() -> None:
    settings = Settings(database_url=UNREACHABLE_DB, cors_origins="http://a, http://b ,")
    assert settings.cors_origin_list == ["http://a", "http://b"]
