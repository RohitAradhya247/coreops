"""Shared fixtures for the API tests."""

from collections.abc import Callable
from typing import Any

import pytest

from coreops_api.config import Settings

# Nothing listens on port 1, so connecting fails fast and deterministically.
UNREACHABLE_DB = "postgresql+psycopg://nobody:nothing@127.0.0.1:1/none"
TEST_JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"


def build_settings(**overrides: Any) -> Settings:
    """Settings for tests: never read from the developer's environment for secrets."""
    values: dict[str, Any] = {
        "database_url": UNREACHABLE_DB,
        "jwt_secret": TEST_JWT_SECRET,
        "cors_origins": "http://localhost:3001",
    }
    values.update(overrides)
    return Settings(**values)


@pytest.fixture(name="make_settings")
def make_settings_fixture() -> Callable[..., Settings]:
    return build_settings
