"""Tests for Postgres roles and grants, against a real database (TEST_DATABASE_URL)."""

from collections.abc import Iterator

import psycopg
import pytest
from psycopg import errors

from coreops_pipelines.config import PipelineSettings
from coreops_pipelines.roles import RoleNames, apply

PROBE = "zz_roles_test_probe"


@pytest.fixture
def roles_applied(db_settings: PipelineSettings) -> Iterator[PipelineSettings]:
    apply(db_settings)
    apply(db_settings)  # second run must be a no-op, not an error
    # A mart and a raw table created the way dbt and the loader will create them.
    with psycopg.connect(db_settings.dbt_conninfo()) as conn:
        conn.execute(f"CREATE TABLE IF NOT EXISTS marts.{PROBE} (n int)")
        conn.execute(f"CREATE TABLE IF NOT EXISTS raw.{PROBE} (n int)")
        conn.execute(f"TRUNCATE marts.{PROBE}")
        conn.execute(f"INSERT INTO marts.{PROBE} VALUES (1)")
    yield db_settings
    with psycopg.connect(db_settings.dbt_conninfo()) as conn:
        conn.execute(f"DROP TABLE IF EXISTS marts.{PROBE}")
        conn.execute(f"DROP TABLE IF EXISTS raw.{PROBE}")


def connect_as(settings: PipelineSettings, which: str) -> psycopg.Connection[tuple[object, ...]]:
    """Connect as the dbt, app or chatbot role configured in settings (the test roles)."""
    names = RoleNames.from_settings(settings)
    role, password = {
        "dbt": (names.dbt, settings.coreops_dbt_password),
        "app": (names.app, settings.coreops_app_password),
        "chatbot": (names.chatbot, settings.coreops_chatbot_password),
    }[which]
    return psycopg.connect(settings.conninfo(role, password), autocommit=True)


def test_db_tests_use_their_own_roles(db_settings: PipelineSettings) -> None:
    assert RoleNames.from_settings(db_settings) == RoleNames(
        "coreops_test_dbt", "coreops_test_app", "coreops_test_chatbot_ro"
    )


def test_chatbot_can_read_marts_created_later_by_dbt(roles_applied: PipelineSettings) -> None:
    with connect_as(roles_applied, "chatbot") as conn:
        assert conn.execute(f"SELECT n FROM marts.{PROBE}").fetchall() == [(1,)]


@pytest.mark.parametrize(
    "statement",
    [
        f"INSERT INTO marts.{PROBE} VALUES (2)",
        f"CREATE TABLE marts.{PROBE}_new (n int)",
        f"SELECT * FROM raw.{PROBE}",
        "CREATE TEMP TABLE t (n int)",
    ],
)
def test_chatbot_cannot_write_or_leave_marts(
    roles_applied: PipelineSettings, statement: str
) -> None:
    with (
        connect_as(roles_applied, "chatbot") as conn,
        pytest.raises((errors.InsufficientPrivilege, errors.ReadOnlySqlTransaction)),
    ):
        conn.execute(statement)


def test_chatbot_sessions_are_read_only_with_a_timeout(roles_applied: PipelineSettings) -> None:
    with connect_as(roles_applied, "chatbot") as conn:
        assert conn.execute("SHOW default_transaction_read_only").fetchone() == ("on",)
        assert conn.execute("SHOW statement_timeout").fetchone() == ("10s",)


def test_app_reads_marts_owns_app_and_cannot_touch_raw(roles_applied: PipelineSettings) -> None:
    with connect_as(roles_applied, "app") as conn:
        assert conn.execute(f"SELECT count(*) FROM marts.{PROBE}").fetchone() == (1,)
        conn.execute("CREATE TABLE IF NOT EXISTS app.zz_probe (n int)")
        conn.execute("DROP TABLE app.zz_probe")
        with pytest.raises(errors.InsufficientPrivilege):
            conn.execute(f"SELECT * FROM raw.{PROBE}")


def test_dbt_owns_the_warehouse_schemas(roles_applied: PipelineSettings) -> None:
    with connect_as(roles_applied, "dbt") as conn:
        owners = conn.execute(
            "SELECT nspname, pg_get_userbyid(nspowner) FROM pg_namespace "
            "WHERE nspname IN ('raw', 'staging', 'intermediate', 'marts') ORDER BY 1"
        ).fetchall()
    dbt = roles_applied.coreops_dbt_role
    assert owners == [(s, dbt) for s in ("intermediate", "marts", "raw", "staging")]
