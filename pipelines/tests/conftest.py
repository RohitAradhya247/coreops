"""Shared test helpers for the pipelines package."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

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
