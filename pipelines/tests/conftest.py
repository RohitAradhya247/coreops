"""Shared test helpers for the pipelines package."""

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import psycopg
import pytest
from psycopg import sql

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


TEST_DB_SUFFIX = "_pipelines_test"

# Roles are cluster-wide, so the DB tests create and use their own roles and never touch the
# real ones. test_real_roles_untouched (run last, see pytest_collection_modifyitems) proves it.
TEST_ROLES: dict[str, Any] = {
    "coreops_dbt_role": "coreops_test_dbt",
    "coreops_app_role": "coreops_test_app",
    "coreops_chatbot_role": "coreops_test_chatbot_ro",
    "coreops_dbt_password": "test-dbt-pw",
    "coreops_app_password": "test-app-pw",
    "coreops_chatbot_password": "test-chatbot-pw",
}
REAL_ROLE_NAMES = ("coreops_dbt", "coreops_app", "coreops_chatbot_ro")
LAST_TEST = "test_real_roles_untouched"

# Everything about a role that a test could change: password verifier (a new salt on every
# ALTER ROLE ... PASSWORD, even to the same value), attributes and per-role settings.
ROLE_STATE_SQL = """
SELECT a.rolname, a.rolpassword, a.rolcanlogin, a.rolsuper, a.rolcreatedb, a.rolcreaterole,
       a.rolvaliduntil::text,
       (SELECT array_agg(c ORDER BY c) FROM pg_db_role_setting s, unnest(s.setconfig) c
        WHERE s.setrole = a.oid) AS settings
FROM pg_authid a WHERE a.rolname = ANY(%s) ORDER BY a.rolname
"""

RoleState = list[tuple[object, ...]]


def owner_url_parts() -> Any:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("needs a running Postgres; set TEST_DATABASE_URL (CI always does)")
    return urlsplit(url.replace("postgresql+psycopg://", "postgresql://"))


def owner_conninfo(parts: Any, dbname: str | None = None) -> str:
    return (
        f"host={parts.hostname} port={parts.port or 5432} "
        f"dbname={dbname or parts.path.lstrip('/')} user={parts.username} "
        f"password={parts.password}"
    )


def real_role_state(parts: Any) -> RoleState:
    with psycopg.connect(owner_conninfo(parts)) as conn:
        return conn.execute(ROLE_STATE_SQL, (list(REAL_ROLE_NAMES),)).fetchall()


@pytest.fixture(scope="session")
def real_roles_before() -> RoleState:
    """The real roles' state before any DB test runs (first requested by every DB test)."""
    return real_role_state(owner_url_parts())


@pytest.fixture(scope="session")
def test_database(real_roles_before: RoleState) -> str:
    """A fresh `<name>_pipelines_test` database, created once per session.

    Dropped first so no table owned by another role (for example from a run before the test
    roles existed) is left behind.
    """
    parts = owner_url_parts()
    name = str(parts.path).lstrip("/") + TEST_DB_SUFFIX
    with psycopg.connect(owner_conninfo(parts), autocommit=True) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        )
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    return name


@pytest.fixture
def db_settings(tmp_path: Path, test_database: str) -> PipelineSettings:
    """Settings for the test database, using the test roles only (skips without a DB).

    The tests load fixture data into `raw`, so they use their own database and never touch
    the data in the real one; they use their own roles, so they never touch the real roles.
    """
    parts = owner_url_parts()
    return make_settings(
        data_dir=tmp_path / "data",
        db_host=parts.hostname,
        db_host_port=parts.port or 5432,
        postgres_db=test_database,
        postgres_user=parts.username,
        postgres_password=parts.password,
        **TEST_ROLES,
    )


TEST_ROLE_NAMES = sorted(
    TEST_ROLES[key] for key in ("coreops_dbt_role", "coreops_app_role", "coreops_chatbot_role")
)


@pytest.fixture
def real_role_problems(real_roles_before: RoleState) -> Callable[[], list[str]]:
    """For test_real_roles_untouched: returns what is wrong now (empty list = all good)."""
    parts = owner_url_parts()

    def problems() -> list[str]:
        found: list[str] = []
        now = real_role_state(parts)
        if now != real_roles_before:
            before = {str(r[0]): r for r in real_roles_before}
            after = {str(r[0]): r for r in now}
            changed = sorted(
                n for n in before.keys() | after.keys() if before.get(n) != after.get(n)
            )
            found.append(f"real roles changed during the test run: {changed}")
        with psycopg.connect(owner_conninfo(parts)) as conn:
            rows = conn.execute(
                "SELECT rolname FROM pg_roles WHERE rolname = ANY(%s) ORDER BY 1",
                (TEST_ROLE_NAMES,),
            ).fetchall()
        if [str(name) for (name,) in rows] != TEST_ROLE_NAMES:
            found.append(f"test roles missing, DB tests did not run under them: {rows}")
        if set(TEST_ROLE_NAMES) & set(REAL_ROLE_NAMES):
            found.append("a test role uses a real role name")
        return found

    return problems


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Run the real-roles check after every other test."""
    items.sort(key=lambda item: item.name == LAST_TEST)
