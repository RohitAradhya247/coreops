"""Tests for Postgres roles and grants, against a real database (TEST_DATABASE_URL)."""

from collections.abc import Callable, Iterator

import psycopg
import pytest
from psycopg import errors

from coreops_core.secrets import PLACEHOLDERS, PlaceholderSecretError
from coreops_core.testing import TEST_ROLE_NAMES
from coreops_pipelines.config import PipelineSettings
from coreops_pipelines.roles import apply, check_secrets, role_names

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
    """Connect as the dbt, app, chatbot or migrator role in settings (the test roles)."""
    names = role_names(settings)
    role, password = {
        "dbt": (names.dbt, settings.coreops_dbt_password),
        "app": (names.app, settings.coreops_app_password),
        "chatbot": (names.chatbot, settings.coreops_chatbot_password),
        "migrator": (names.migrator, settings.coreops_migrator_password),
    }[which]
    return psycopg.connect(settings.conninfo(role, password), autocommit=True)


def test_db_tests_use_their_own_roles(db_settings: PipelineSettings) -> None:
    assert role_names(db_settings) == TEST_ROLE_NAMES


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


def test_app_reads_marts_and_cannot_touch_raw(roles_applied: PipelineSettings) -> None:
    with connect_as(roles_applied, "app") as conn:
        assert conn.execute(f"SELECT count(*) FROM marts.{PROBE}").fetchone() == (1,)
        with pytest.raises(errors.InsufficientPrivilege):
            conn.execute(f"SELECT * FROM raw.{PROBE}")


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE TABLE app.zz_probe (n int)",
        f"CREATE TABLE marts.{PROBE}_app (n int)",
        f"INSERT INTO marts.{PROBE} VALUES (2)",
    ],
)
def test_app_has_no_ddl_and_cannot_write_marts(
    roles_applied: PipelineSettings, statement: str
) -> None:
    with connect_as(roles_applied, "app") as conn, pytest.raises(errors.InsufficientPrivilege):
        conn.execute(statement)


def test_app_sessions_have_a_timeout(roles_applied: PipelineSettings) -> None:
    with connect_as(roles_applied, "app") as conn:
        assert conn.execute("SHOW statement_timeout").fetchone() == ("15s",)


def test_migrator_owns_app_and_can_create_there(roles_applied: PipelineSettings) -> None:
    with connect_as(roles_applied, "migrator") as conn:
        owner = conn.execute(
            "SELECT pg_get_userbyid(nspowner) FROM pg_namespace WHERE nspname = 'app'"
        ).fetchone()
        assert owner == (roles_applied.coreops_migrator_role,)
        conn.execute("CREATE TABLE app.zz_probe (n int)")
        conn.execute("DROP TABLE app.zz_probe")
        with pytest.raises(errors.InsufficientPrivilege):
            conn.execute(f"SELECT * FROM marts.{PROBE}")


def test_dbt_owns_the_warehouse_schemas(roles_applied: PipelineSettings) -> None:
    with connect_as(roles_applied, "dbt") as conn:
        owners = conn.execute(
            "SELECT nspname, pg_get_userbyid(nspowner) FROM pg_namespace "
            "WHERE nspname IN ('raw', 'staging', 'intermediate', 'marts') ORDER BY 1"
        ).fetchall()
    dbt = roles_applied.coreops_dbt_role
    assert owners == [(s, dbt) for s in ("intermediate", "marts", "raw", "staging")]


def test_make_db_roles_refuses_a_placeholder_owner_password(
    make_settings: Callable[..., PipelineSettings],
) -> None:
    settings = make_settings(postgres_password=PLACEHOLDERS["POSTGRES_PASSWORD"])
    with pytest.raises(PlaceholderSecretError, match="POSTGRES_PASSWORD"):
        check_secrets(settings)


def test_make_db_roles_allows_placeholders_with_the_ci_flag(
    make_settings: Callable[..., PipelineSettings],
) -> None:
    check_secrets(
        make_settings(
            postgres_password=PLACEHOLDERS["POSTGRES_PASSWORD"], allow_placeholder_secrets=True
        )
    )
