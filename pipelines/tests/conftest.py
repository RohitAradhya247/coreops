"""Shared test helpers for the pipelines package.

The database fixtures every package shares (pg_server, fresh_database, the real-roles check)
are in the repo-root conftest.py.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from coreops_core.testing import TEST_ROLE_NAMES, TEST_ROLE_PASSWORDS, PgServer
from coreops_pipelines.config import PipelineSettings


def make_settings(**overrides: Any) -> PipelineSettings:
    """Settings that never read the developer's real .env."""
    values: dict[str, Any] = {
        "postgres_db": "test",
        "postgres_user": "test",
        "postgres_password": "test",
        "coreops_dbt_password": "dbt-pw",
        "coreops_app_password": "app-pw",
        "coreops_migrator_password": "migrator-pw",
        "coreops_chat_exec_password": "chat-exec-pw",
        "coreops_chat_support_password": "chat-support-pw",
        "coreops_chat_analyst_password": "chat-analyst-pw",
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


# The coreops_test_* roles (coreops_core.testing), as PipelineSettings fields.
TEST_ROLES: dict[str, Any] = {
    "coreops_dbt_role": TEST_ROLE_NAMES.dbt,
    "coreops_app_role": TEST_ROLE_NAMES.app,
    "coreops_migrator_role": TEST_ROLE_NAMES.migrator,
    "coreops_chat_exec_role": TEST_ROLE_NAMES.chat_exec,
    "coreops_chat_support_role": TEST_ROLE_NAMES.chat_support,
    "coreops_chat_analyst_role": TEST_ROLE_NAMES.chat_analyst,
    "coreops_retired_chatbot_role": TEST_ROLE_NAMES.retired_chatbot,
    "coreops_dbt_password": TEST_ROLE_PASSWORDS.dbt,
    "coreops_app_password": TEST_ROLE_PASSWORDS.app,
    "coreops_migrator_password": TEST_ROLE_PASSWORDS.migrator,
    "coreops_chat_exec_password": TEST_ROLE_PASSWORDS.chat_exec,
    "coreops_chat_support_password": TEST_ROLE_PASSWORDS.chat_support,
    "coreops_chat_analyst_password": TEST_ROLE_PASSWORDS.chat_analyst,
}


@pytest.fixture(scope="session")
def test_database(fresh_database: Callable[[str], str]) -> str:
    """A fresh `<name>_pipelines_test` database, created once per session."""
    return fresh_database("pipelines_test")


@pytest.fixture
def db_settings(tmp_path: Path, pg_server: PgServer, test_database: str) -> PipelineSettings:
    """Settings for the test database, using the test roles only (skips without a DB).

    The tests load fixture data into `raw`, so they use their own database and never touch
    the data in the real one; they use their own roles, so they never touch the real roles.
    """
    return make_settings(
        data_dir=tmp_path / "data",
        db_host=pg_server.host,
        db_host_port=pg_server.port,
        postgres_db=test_database,
        postgres_user=pg_server.user,
        postgres_password=pg_server.password,
        **TEST_ROLES,
    )
