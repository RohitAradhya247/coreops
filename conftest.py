"""Fixtures shared by every package's database tests (repo root, so pytest loads it for all).

The DB tests need TEST_DATABASE_URL (an owner role on a running Postgres); without it they skip.
Each suite creates its own database from it and uses the coreops_test_* roles, never the real ones.
"""

import os
from collections.abc import Callable

import psycopg
import pytest
from psycopg import sql

from coreops_core.testing import REAL_ROLE_NAMES, TEST_ROLE_NAMES, PgServer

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
# The active test roles (the retired chatbot role's test name is dropped by db_roles.apply).
TEST_ROLES_SORTED = sorted(
    (
        TEST_ROLE_NAMES.dbt,
        TEST_ROLE_NAMES.app,
        TEST_ROLE_NAMES.migrator,
        *TEST_ROLE_NAMES.chat_roles().values(),
    )
)


def real_role_state(server: PgServer) -> RoleState:
    with psycopg.connect(server.conninfo()) as conn:
        return conn.execute(ROLE_STATE_SQL, (list(REAL_ROLE_NAMES),)).fetchall()


@pytest.fixture(scope="session")
def pg_server() -> PgServer:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("needs a running Postgres; set TEST_DATABASE_URL (CI always does)")
    return PgServer.from_url(url)


@pytest.fixture(scope="session")
def real_roles_before(pg_server: PgServer) -> RoleState:
    """The real roles' state before any DB test runs (first requested by every DB test)."""
    return real_role_state(pg_server)


@pytest.fixture(scope="session")
def fresh_database(pg_server: PgServer, real_roles_before: RoleState) -> Callable[[str], str]:
    """Factory: (re)create `<main db>_<suffix>` and return its name.

    Dropped first so no table owned by another role (for example from an earlier run) is left.
    """

    def create(suffix: str) -> str:
        name = f"{pg_server.database}_{suffix}"
        with psycopg.connect(pg_server.conninfo(), autocommit=True) as conn:
            conn.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
            )
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        return name

    return create


@pytest.fixture
def real_role_problems(
    pg_server: PgServer, real_roles_before: RoleState
) -> Callable[[], list[str]]:
    """For test_real_roles_untouched: returns what is wrong now (empty list = all good)."""

    def problems() -> list[str]:
        found: list[str] = []
        now = real_role_state(pg_server)
        if now != real_roles_before:
            before = {str(r[0]): r for r in real_roles_before}
            after = {str(r[0]): r for r in now}
            changed = sorted(
                n for n in before.keys() | after.keys() if before.get(n) != after.get(n)
            )
            found.append(f"real roles changed during the test run: {changed}")
        with psycopg.connect(pg_server.conninfo()) as conn:
            rows = conn.execute(
                "SELECT rolname FROM pg_roles WHERE rolname = ANY(%s) ORDER BY 1",
                (TEST_ROLES_SORTED,),
            ).fetchall()
        if [str(name) for (name,) in rows] != TEST_ROLES_SORTED:
            found.append(f"test roles missing, DB tests did not run under them: {rows}")
        if set(TEST_ROLES_SORTED) & set(REAL_ROLE_NAMES):
            found.append("a test role uses a real role name")
        return found

    return problems


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Run the real-roles check after every other test."""
    items.sort(key=lambda item: item.name == LAST_TEST)
