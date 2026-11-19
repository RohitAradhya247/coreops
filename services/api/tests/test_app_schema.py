"""The app schema after migration: tables, the API role's privileges, append-only audit log."""

import psycopg
import pytest
from psycopg import errors

from coreops_api.setup import run_migrations

from .conftest import ApiTestDb

AUDIT_INSERT = (
    "INSERT INTO app.audit_log (request_id, event, method, route, status_code, duration_ms) "
    "VALUES (gen_random_uuid(), 'api_request', 'GET', '/probe', 200, 1.0)"
)


def connect(api_db: ApiTestDb, role: str) -> psycopg.Connection[tuple[object, ...]]:
    return psycopg.connect(api_db.conninfo(role), autocommit=True)


def test_migrations_are_idempotent(api_db: ApiTestDb) -> None:
    run_migrations(api_db.setup)  # already at head: a no-op, not an error
    with connect(api_db, "owner") as conn:
        assert conn.execute("SELECT version_num FROM app.alembic_version").fetchall() == [("0002",)]


def test_app_schema_tables_belong_to_the_migrator(api_db: ApiTestDb) -> None:
    with connect(api_db, "owner") as conn:
        owners = conn.execute(
            "SELECT tablename, tableowner FROM pg_tables WHERE schemaname = 'app' ORDER BY 1"
        ).fetchall()
    migrator = api_db.setup.coreops_migrator_role
    tables = ("alembic_version", "audit_log", "chat_turns", "llm_calls", "users")
    assert owners == [(name, migrator) for name in tables]
    with connect(api_db, "owner") as conn:
        rag = conn.execute(
            "SELECT tablename, tableowner FROM pg_tables WHERE schemaname = 'rag' ORDER BY 1"
        ).fetchall()
    assert rag == [("chunks", migrator), ("documents", migrator)]


def test_app_role_can_read_users_and_stamp_last_login(api_db: ApiTestDb) -> None:
    with connect(api_db, "app") as conn:
        rows = conn.execute("SELECT role FROM app.users WHERE email LIKE '%@coreops.example'")
        assert sorted(str(r[0]) for r in rows) == ["admin", "analyst", "exec", "support"]
        conn.execute("UPDATE app.users SET last_login_at = now() WHERE role = 'exec'")


def test_app_role_can_append_and_read_the_audit_log(api_db: ApiTestDb) -> None:
    with connect(api_db, "app") as conn:
        conn.execute(AUDIT_INSERT)
        row = conn.execute("SELECT count(*) FROM app.audit_log WHERE route = '/probe'").fetchone()
        assert row is not None and int(str(row[0])) >= 1


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE app.users SET role = 'admin'",
        "UPDATE app.users SET password_hash = 'x'",
        "UPDATE app.users SET is_active = false",
        "INSERT INTO app.users (email, role, password_hash) VALUES ('x@y.z', 'admin', 'x')",
        "DELETE FROM app.users",
        "UPDATE app.audit_log SET status_code = 500",
        "DELETE FROM app.audit_log",
        "TRUNCATE app.audit_log",
        "CREATE TABLE app.zz_probe (n int)",
        "DROP TABLE app.audit_log",
        "SELECT * FROM app.alembic_version",
    ],
)
def test_app_role_is_refused(api_db: ApiTestDb, statement: str) -> None:
    with connect(api_db, "app") as conn, pytest.raises(errors.InsufficientPrivilege):
        conn.execute(statement)


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE app.audit_log SET status_code = 500",
        "DELETE FROM app.audit_log",
        "TRUNCATE app.audit_log",
    ],
)
def test_audit_log_is_append_only_even_for_its_owner(api_db: ApiTestDb, statement: str) -> None:
    with connect(api_db, "migrator") as conn:
        conn.execute(AUDIT_INSERT)
        with pytest.raises(errors.InsufficientPrivilege, match="append-only"):
            conn.execute(statement)


LLM_CALL_INSERT = (
    "INSERT INTO app.llm_calls (request_id, feature, provider, model_requested, latency_ms, status)"
    " VALUES (gen_random_uuid(), 'chat.sql', 'scripted', 'claude-opus-5-5', 1.0, 'ok')"
)
CHAT_TURN_INSERT = (
    "INSERT INTO app.chat_turns (id, request_id, conversation_id, user_id, user_email, role,"
    " scope, question, status, duration_ms) VALUES (gen_random_uuid(), gen_random_uuid(),"
    " gen_random_uuid(), gen_random_uuid(), 'a@b.c', 'analyst', 'analyst', 'q', 'answered', 1)"
)


def test_app_role_appends_llm_calls_and_chat_turns_and_reads_documents(api_db: ApiTestDb) -> None:
    with connect(api_db, "app") as conn:
        conn.execute(LLM_CALL_INSERT)
        conn.execute(CHAT_TURN_INSERT)
        conn.execute("SELECT count(*) FROM rag.chunks")
        for statement in (
            "INSERT INTO rag.documents (slug, title, version, content_sha256, synthetic, body)"
            " VALUES ('x', 'x', '1', 'x', true, 'x')",
            "DELETE FROM rag.chunks",
        ):
            with pytest.raises(errors.InsufficientPrivilege):
                conn.execute(statement)


@pytest.mark.parametrize("table", ["llm_calls", "chat_turns"])
@pytest.mark.parametrize("verb", ["UPDATE app.{} SET occurred_at = now()", "DELETE FROM app.{}",
                                  "TRUNCATE app.{}"])  # fmt: skip
def test_llm_calls_and_chat_turns_are_append_only_even_for_their_owner(
    api_db: ApiTestDb, table: str, verb: str
) -> None:
    with connect(api_db, "migrator") as conn:
        conn.execute(LLM_CALL_INSERT if table == "llm_calls" else CHAT_TURN_INSERT)
        with pytest.raises(errors.InsufficientPrivilege, match="append-only"):
            conn.execute(verb.format(table))
