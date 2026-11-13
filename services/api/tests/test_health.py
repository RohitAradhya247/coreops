"""Tests for the health endpoints."""

import os
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from coreops_api.config import Settings
from coreops_api.main import create_app


def test_health_returns_ok(make_settings: Callable[..., Settings]) -> None:
    response = TestClient(create_app(make_settings())).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_db_returns_503_when_db_unreachable(make_settings: Callable[..., Settings]) -> None:
    response = TestClient(create_app(make_settings())).get("/health/db")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


@pytest.mark.skipif(
    "TEST_DATABASE_URL" not in os.environ,
    reason="needs a running Postgres; set TEST_DATABASE_URL (CI always does)",
)
def test_health_db_returns_ok_with_real_db(make_settings: Callable[..., Settings]) -> None:
    app = create_app(make_settings(database_url=os.environ["TEST_DATABASE_URL"]))
    response = TestClient(app).get("/health/db")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
