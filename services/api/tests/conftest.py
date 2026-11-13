"""Shared fixtures for the API tests."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest

from coreops_api.config import Settings
from coreops_api.setup import SetupSettings, apply_roles, run_migrations, seed_users
from coreops_core.testing import TEST_ROLE_NAMES, TEST_ROLE_PASSWORDS, PgServer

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
        "coreops_chatbot_role": TEST_ROLE_NAMES.chatbot,
        "coreops_migrator_role": TEST_ROLE_NAMES.migrator,
        "coreops_dbt_password": TEST_ROLE_PASSWORDS.dbt,
        "coreops_app_password": TEST_ROLE_PASSWORDS.app,
        "coreops_chatbot_password": TEST_ROLE_PASSWORDS.chatbot,
        "coreops_migrator_password": TEST_ROLE_PASSWORDS.migrator,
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
    return ApiTestDb(server=pg_server, name=name, setup=setup)
