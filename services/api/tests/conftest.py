"""Shared fixtures for the API tests."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row
from sqlalchemy import create_engine

from coreops_api.auth.passwords import hash_password
from coreops_api.auth.roles import Role
from coreops_api.config import Settings
from coreops_api.main import create_app
from coreops_api.setup import (
    SetupSettings,
    apply_roles,
    demo_email,
    run_migrations,
    seed_users,
)
from coreops_core.testing import TEST_ROLE_NAMES, TEST_ROLE_PASSWORDS, PgServer

from . import mart_fixture

# Nothing listens on port 1, so connecting fails fast and deterministically.
UNREACHABLE_DB = "postgresql+psycopg://nobody:nothing@127.0.0.1:1/none"
TEST_JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"  # gitleaks:allow (test value)


def build_settings(**overrides: Any) -> Settings:
    """Settings for tests: never read from the developer's environment for secrets."""
    values: dict[str, Any] = {
        "database_url": UNREACHABLE_DB,
        "jwt_secret": TEST_JWT_SECRET,
        "cors_origins": "http://localhost:3001",
        # Never pick up a real key or chat logins from the environment.
        "anthropic_api_key": None,
        "chat_scripted_llm": False,
        "chat_eval_key": None,
        "chat_exec_database_url": None,
        "chat_support_database_url": None,
        "chat_analyst_database_url": None,
    }
    values.update(overrides)
    return Settings(**values)


@pytest.fixture(name="make_settings")
def make_settings_fixture() -> Callable[..., Settings]:
    return build_settings


# --- Database fixtures (skip without TEST_DATABASE_URL) ---------------------------------

TEST_DEMO_PASSWORDS = {
    "demo_exec_password": "test-exec-password",
    "demo_analyst_password": "test-analyst-password",
    "demo_support_password": "test-support-password",
    "demo_admin_password": "test-admin-password",
}


def setup_settings_for(server: PgServer, database: str, **overrides: Any) -> SetupSettings:
    """SetupSettings for the test database and the coreops_test_* roles, never from .env."""
    values: dict[str, Any] = {
        "db_host": server.host,
        "db_host_port": server.port,
        "postgres_db": database,
        "postgres_user": server.user,
        "postgres_password": server.password,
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
        **TEST_DEMO_PASSWORDS,
    }
    values.update(overrides)
    return SetupSettings(_env_file=None, **values)


@dataclass(frozen=True)
class ApiTestDb:
    """The `<db>_api_test` database: roles applied, migrated, demo users seeded."""

    server: PgServer
    name: str
    setup: SetupSettings

    def conninfo(self, role: str = "owner") -> str:
        """libpq string for the owner or one of the test roles."""
        if role == "owner":
            return self.server.conninfo(dbname=self.name)
        user = getattr(TEST_ROLE_NAMES, role)
        password = getattr(TEST_ROLE_PASSWORDS, role)
        return self.server.conninfo(dbname=self.name, user=user, password=password)

    @property
    def app_url(self) -> str:
        return self.server.url(self.name, TEST_ROLE_NAMES.app, TEST_ROLE_PASSWORDS.app)


@pytest.fixture(scope="session")
def api_db(pg_server: PgServer, fresh_database: Callable[[str], str]) -> ApiTestDb:
    name = fresh_database("api_test")
    setup = setup_settings_for(pg_server, name)
    apply_roles(setup)
    run_migrations(setup)
    seed_users(setup)
    # The marts, as the test dbt role (so the default privileges grant SELECT to the app role).
    dbt_url = pg_server.url(name, TEST_ROLE_NAMES.dbt, TEST_ROLE_PASSWORDS.dbt)
    engine = create_engine(dbt_url)
    with engine.begin() as conn:
        mart_fixture.load(conn)
    engine.dispose()
    return ApiTestDb(server=pg_server, name=name, setup=setup)


ROLE_PASSWORDS: dict[Role, str] = {
    Role.EXEC: TEST_DEMO_PASSWORDS["demo_exec_password"],
    Role.ANALYST: TEST_DEMO_PASSWORDS["demo_analyst_password"],
    Role.SUPPORT: TEST_DEMO_PASSWORDS["demo_support_password"],
    Role.ADMIN: TEST_DEMO_PASSWORDS["demo_admin_password"],
}


def new_client(api_db: ApiTestDb, ip: str = "198.51.100.7", **overrides: Any) -> TestClient:
    """A client for an app on the test database as coreops_test_app, from a given client IP."""
    app = create_app(build_settings(database_url=api_db.app_url, **overrides))
    return TestClient(app, client=(ip, 40000))


@pytest.fixture
def client(api_db: ApiTestDb) -> TestClient:
    return new_client(api_db)


def login(client: TestClient, email: str, password: str) -> str:
    response = client.post("/v1/auth/login", data={"username": email, "password": password})
    assert response.status_code == 200, response.text
    token: str = response.json()["access_token"]
    return token


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session")
def tokens(api_db: ApiTestDb) -> dict[Role, str]:
    """One token per demo role, logged in once per session (from its own IP)."""
    session_client = new_client(api_db, ip="198.51.100.250")
    return {role: login(session_client, demo_email(role), ROLE_PASSWORDS[role]) for role in Role}


def add_user(api_db: ApiTestDb, role: Role, password: str = "an-extra-user-password") -> str:
    """Insert a throwaway user (unique email) as the migrator, for tests that change users."""
    email = f"{role.value}-{uuid.uuid4().hex[:12]}@test.coreops.example"
    with psycopg.connect(api_db.conninfo("migrator")) as conn:
        conn.execute(
            "INSERT INTO app.users (email, role, password_hash) VALUES (%s, %s, %s)",
            (email, role.value, hash_password(password)),
        )
    return email


def audit_rows(api_db: ApiTestDb, where: str, params: tuple[object, ...]) -> list[dict[str, Any]]:
    with psycopg.connect(api_db.conninfo("owner"), row_factory=dict_row) as conn:
        return conn.execute(
            f"SELECT * FROM app.audit_log WHERE {where} ORDER BY id", params
        ).fetchall()
