"""Database setup for the API: roles, migrations and demo users. Every step is idempotent.

Usage (from the repo root, reading .env; or in the docker-compose `setup` service):
    uv run python -m coreops_api.setup roles        same roles and grants as `make db-roles`
    uv run python -m coreops_api.setup migrate      Alembic upgrade, as coreops_migrator
    uv run python -m coreops_api.setup seed-users   one demo user per role
    uv run python -m coreops_api.setup all          the three, in that order

Only this command sees the owner and migrator passwords; the API itself never does.
"""

import argparse
from dataclasses import dataclass

import psycopg
import structlog
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

from coreops_api import migrate
from coreops_api.auth.passwords import hash_password, needs_rehash, verify_password
from coreops_api.auth.roles import Role
from coreops_core import db_roles
from coreops_core.logging import configure_logging
from coreops_core.secrets import refuse_placeholders

log = structlog.get_logger(__name__)

DEMO_EMAIL_DOMAIN = "coreops.example"  # .example is a reserved TLD (RFC 2606)
MIN_DEMO_PASSWORD_LENGTH = 12


class SetupSettings(BaseSettings):
    """The setup command's view of .env. Host-side defaults; compose sets DB_HOST=db."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    db_host: str = "localhost"
    db_host_port: int = 5433
    postgres_db: str
    postgres_user: str
    postgres_password: SecretStr

    coreops_dbt_password: SecretStr
    coreops_app_password: SecretStr
    coreops_migrator_password: SecretStr
    coreops_chat_exec_password: SecretStr
    coreops_chat_support_password: SecretStr
    coreops_chat_analyst_password: SecretStr
    coreops_dbt_role: str = "coreops_dbt"
    coreops_app_role: str = "coreops_app"
    coreops_migrator_role: str = "coreops_migrator"
    coreops_chat_exec_role: str = "coreops_chat_exec"
    coreops_chat_support_role: str = "coreops_chat_support"
    coreops_chat_analyst_role: str = "coreops_chat_analyst"
    # Phase 1's chatbot role, retired in Phase 4 (setup drops it).
    coreops_retired_chatbot_role: str = "coreops_chatbot_ro"

    demo_exec_password: SecretStr = Field(default=SecretStr(""))
    demo_analyst_password: SecretStr = Field(default=SecretStr(""))
    demo_support_password: SecretStr = Field(default=SecretStr(""))
    demo_admin_password: SecretStr = Field(default=SecretStr(""))

    allow_placeholder_secrets: bool = False
    log_level: str = "INFO"

    def role_names(self) -> db_roles.RoleNames:
        return db_roles.RoleNames(
            dbt=self.coreops_dbt_role,
            app=self.coreops_app_role,
            migrator=self.coreops_migrator_role,
            chat_exec=self.coreops_chat_exec_role,
            chat_support=self.coreops_chat_support_role,
            chat_analyst=self.coreops_chat_analyst_role,
            retired_chatbot=self.coreops_retired_chatbot_role,
        )

    def role_passwords(self) -> db_roles.RolePasswords:
        return db_roles.RolePasswords(
            dbt=self.coreops_dbt_password.get_secret_value(),
            app=self.coreops_app_password.get_secret_value(),
            migrator=self.coreops_migrator_password.get_secret_value(),
            chat_exec=self.coreops_chat_exec_password.get_secret_value(),
            chat_support=self.coreops_chat_support_password.get_secret_value(),
            chat_analyst=self.coreops_chat_analyst_password.get_secret_value(),
        )

    def demo_passwords(self) -> dict[Role, str]:
        return {
            Role.EXEC: self.demo_exec_password.get_secret_value(),
            Role.ANALYST: self.demo_analyst_password.get_secret_value(),
            Role.SUPPORT: self.demo_support_password.get_secret_value(),
            Role.ADMIN: self.demo_admin_password.get_secret_value(),
        }

    def owner_conninfo(self) -> str:
        return (
            f"host={self.db_host} port={self.db_host_port} dbname={self.postgres_db} "
            f"user={self.postgres_user} password={self.postgres_password.get_secret_value()}"
        )

    def migrator_url(self) -> str:
        return URL.create(
            "postgresql+psycopg",
            username=self.coreops_migrator_role,
            password=self.coreops_migrator_password.get_secret_value(),
            host=self.db_host,
            port=self.db_host_port,
            database=self.postgres_db,
        ).render_as_string(hide_password=False)

    def migrator_conninfo(self) -> str:
        return (
            f"host={self.db_host} port={self.db_host_port} dbname={self.postgres_db} "
            f"user={self.coreops_migrator_role} "
            f"password={self.coreops_migrator_password.get_secret_value()}"
        )


class SetupError(RuntimeError):
    """A setup step can't run with the values given. The message never contains a secret."""


def demo_email(role: Role) -> str:
    return f"{role.value}@{DEMO_EMAIL_DOMAIN}"


def check_demo_passwords(settings: SetupSettings) -> dict[Role, str]:
    passwords = settings.demo_passwords()
    too_short = [
        f"DEMO_{role.name}_PASSWORD"
        for role, pw in passwords.items()
        if len(pw) < MIN_DEMO_PASSWORD_LENGTH
    ]
    if too_short:
        raise SetupError(
            f"demo passwords must be at least {MIN_DEMO_PASSWORD_LENGTH} characters: "
            + ", ".join(too_short)
        )
    refuse_placeholders(
        {f"DEMO_{role.name}_PASSWORD": pw for role, pw in passwords.items()}
        | {"COREOPS_MIGRATOR_PASSWORD": settings.coreops_migrator_password.get_secret_value()},
        allow=settings.allow_placeholder_secrets,
    )
    return passwords


@dataclass(frozen=True)
class SeedResult:
    created: list[str]
    password_updated: list[str]
    unchanged: list[str]


def seed_users(settings: SetupSettings) -> SeedResult:
    """Upsert one active demo user per role. The hash only changes when the password did."""
    passwords = check_demo_passwords(settings)
    created: list[str] = []
    updated: list[str] = []
    unchanged: list[str] = []
    with psycopg.connect(settings.migrator_conninfo()) as conn:
        for role, password in passwords.items():
            email = demo_email(role)
            row = conn.execute(
                "SELECT password_hash FROM app.users WHERE email = %s", (email,)
            ).fetchone()
            if row is None:
                conn.execute(
                    "INSERT INTO app.users (email, role, password_hash) VALUES (%s, %s, %s)",
                    (email, role.value, hash_password(password)),
                )
                created.append(email)
                continue
            current_hash = str(row[0])
            if verify_password(current_hash, password) and not needs_rehash(current_hash):
                conn.execute(
                    "UPDATE app.users SET role = %s, is_active = true WHERE email = %s",
                    (role.value, email),
                )
                unchanged.append(email)
            else:
                conn.execute(
                    "UPDATE app.users SET role = %s, is_active = true, password_hash = %s "
                    "WHERE email = %s",
                    (role.value, hash_password(password), email),
                )
                updated.append(email)
    result = SeedResult(created, updated, unchanged)
    log.info(
        "demo_users_seeded",
        created=result.created,
        password_updated=result.password_updated,
        unchanged=result.unchanged,
    )
    return result


def check_role_secrets(settings: SetupSettings) -> db_roles.RolePasswords:
    """Refuse placeholder values for the owner password and every role password."""
    passwords = settings.role_passwords()
    refuse_placeholders(
        {
            "POSTGRES_PASSWORD": settings.postgres_password.get_secret_value(),
            "COREOPS_DBT_PASSWORD": passwords.dbt,
            "COREOPS_APP_PASSWORD": passwords.app,
            "COREOPS_MIGRATOR_PASSWORD": passwords.migrator,
            "COREOPS_CHAT_EXEC_PASSWORD": passwords.chat_exec,
            "COREOPS_CHAT_SUPPORT_PASSWORD": passwords.chat_support,
            "COREOPS_CHAT_ANALYST_PASSWORD": passwords.chat_analyst,
        },
        allow=settings.allow_placeholder_secrets,
    )
    return passwords


def apply_roles(settings: SetupSettings) -> None:
    passwords = check_role_secrets(settings)
    db_roles.apply(
        settings.owner_conninfo(), settings.postgres_db, settings.role_names(), passwords
    )


def run_migrations(settings: SetupSettings) -> None:
    migrate.upgrade(settings.migrator_url(), app_role=settings.coreops_app_role)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("step", choices=["roles", "migrate", "seed-users", "all"])
    args = parser.parse_args(argv)
    settings = SetupSettings()  # values come from .env / the environment
    configure_logging(settings.log_level)
    if args.step in ("roles", "all"):
        apply_roles(settings)
    if args.step in ("migrate", "all"):
        run_migrations(settings)
    if args.step in ("seed-users", "all"):
        seed_users(settings)


if __name__ == "__main__":
    main()
