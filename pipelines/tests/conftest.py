"""Shared test helpers for the pipelines package."""

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest
from pydantic import ValidationError

from coreops_pipelines.config import PipelineSettings


def make_settings(**overrides: Any) -> PipelineSettings:
    """Settings that never read the developer's real .env."""
    values: dict[str, Any] = {
        "postgres_db": "test",
        "postgres_user": "test",
        "postgres_password": "test",
        "coreops_dbt_password": "dbt-pw",
        "coreops_app_password": "app-pw",
        "coreops_chatbot_password": "chatbot-pw",
    }
    values.update(overrides)
    return PipelineSettings(_env_file=None, **values)


@pytest.fixture(name="make_settings")
def make_settings_fixture() -> Callable[..., PipelineSettings]:
    """The settings factory, for tests that need non-default values."""
    return make_settings


@pytest.fixture
def settings(tmp_path: Path) -> PipelineSettings:
    return make_settings(data_dir=tmp_path / "data")


@pytest.fixture
def db_settings(tmp_path: Path) -> PipelineSettings:
    """Settings for the real test database in TEST_DATABASE_URL (skips without it).

    Roles are cluster-wide, so role passwords come from the developer's .env
    when there is one; the tests then never change the passwords the local
    stack uses. CI has no .env and uses the defaults above.
    """
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("needs a running Postgres; set TEST_DATABASE_URL (CI always does)")
    parts = urlsplit(url.replace("postgresql+psycopg://", "postgresql://"))
    overrides: dict[str, Any] = {
        "data_dir": tmp_path / "data",
        "db_host": parts.hostname,
        "db_host_port": parts.port or 5432,
        "postgres_db": parts.path.lstrip("/"),
        "postgres_user": parts.username,
        "postgres_password": parts.password,
    }
    try:
        local = PipelineSettings()
    except ValidationError:
        pass
    else:
        overrides |= {
            "coreops_dbt_password": local.coreops_dbt_password,
            "coreops_app_password": local.coreops_app_password,
            "coreops_chatbot_password": local.coreops_chatbot_password,
        }
    return make_settings(**overrides)
