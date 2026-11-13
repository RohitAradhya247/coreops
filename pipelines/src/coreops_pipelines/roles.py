"""Create or update the CoreOps Postgres roles, schemas and grants. Safe to run any number of times.

Usage:
    uv run python -m coreops_pipelines.roles      (or: make db-roles)

Roles (names from PipelineSettings, real defaults below; passwords from .env):
- coreops_dbt         owns raw, staging, intermediate, marts. Used by the loader and dbt.
- coreops_app         owns the app schema; SELECT on marts. Used by the API (from Phase 2).
- coreops_chatbot_ro  SELECT on marts only, read-only sessions, 10 s statement timeout.
                      Used by the Phase 4 text-to-SQL chatbot.

The owner role (POSTGRES_USER) runs this script and nothing else.

Why a script and not infra/postgres/init: the init folder only runs when the
data volume is first created, and plain SQL there can't read passwords from
the environment.
"""

from dataclasses import dataclass

import psycopg
import structlog
from psycopg import sql
from pydantic import SecretStr

from coreops_core.logging import configure_logging
from coreops_pipelines.config import PipelineSettings

log = structlog.get_logger(__name__)

WAREHOUSE_SCHEMAS = ("raw", "staging", "intermediate", "marts")
APP_SCHEMA = "app"
CHATBOT_STATEMENT_TIMEOUT = "10s"


@dataclass(frozen=True)
class RoleSpec:
    name: str
    password: SecretStr


@dataclass(frozen=True)
class RoleNames:
    dbt: str
    app: str
    chatbot: str

    @classmethod
    def from_settings(cls, settings: PipelineSettings) -> "RoleNames":
        return cls(
            settings.coreops_dbt_role, settings.coreops_app_role, settings.coreops_chatbot_role
        )


def role_specs(settings: PipelineSettings) -> list[RoleSpec]:
    names = RoleNames.from_settings(settings)
    return [
        RoleSpec(names.dbt, settings.coreops_dbt_password),
        RoleSpec(names.app, settings.coreops_app_password),
        RoleSpec(names.chatbot, settings.coreops_chatbot_password),
    ]


def upsert_role(cur: psycopg.Cursor[tuple[object, ...]], role: RoleSpec) -> None:
    """CREATE the role, or ALTER it if it exists, so the password always matches .env."""
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role.name,))
    verb = "ALTER" if cur.fetchone() else "CREATE"
    # Utility statements can't take bind parameters; Literal quotes the value safely.
    cur.execute(
        sql.SQL("{} ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {}").format(
            sql.SQL(verb),
            sql.Identifier(role.name),
            sql.Literal(role.password.get_secret_value()),
        )
    )
    log.info("role_upserted", role=role.name, action=verb.lower())


def statements(database: str, names: RoleNames) -> list[sql.Composed]:
    """Every schema, ownership and grant statement, in order. All are idempotent."""
    ident = sql.Identifier
    db, dbt, app, bot = ident(database), ident(names.dbt), ident(names.app), ident(names.chatbot)
    out: list[sql.Composed] = [
        # Nobody gets database-wide extras by default; each role is granted what it needs.
        sql.SQL("REVOKE TEMPORARY ON DATABASE {} FROM PUBLIC").format(db),
        sql.SQL("GRANT CONNECT ON DATABASE {} TO {}, {}, {}").format(db, dbt, app, bot),
        sql.SQL("GRANT TEMPORARY ON DATABASE {} TO {}, {}").format(db, dbt, app),
    ]
    for schema in WAREHOUSE_SCHEMAS:
        s = ident(schema)
        out += [
            sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(s),
            sql.SQL("ALTER SCHEMA {} OWNER TO {}").format(s, dbt),
        ]
    marts = ident("marts")
    out += [
        sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(ident(APP_SCHEMA)),
        sql.SQL("ALTER SCHEMA {} OWNER TO {}").format(ident(APP_SCHEMA), app),
        # Readers of marts: tables that exist now...
        sql.SQL("GRANT USAGE ON SCHEMA {} TO {}, {}").format(marts, app, bot),
        sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA {} TO {}, {}").format(marts, app, bot),
        # ...and tables dbt creates later (dbt drops and recreates them on every run).
        sql.SQL(
            "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA {} GRANT SELECT ON TABLES TO {}, {}"
        ).format(dbt, marts, app, bot),
        # Chatbot sessions start read-only and can't run away.
        sql.SQL("ALTER ROLE {} SET default_transaction_read_only = on").format(bot),
        sql.SQL("ALTER ROLE {} SET statement_timeout = {}").format(
            bot, sql.Literal(CHATBOT_STATEMENT_TIMEOUT)
        ),
    ]
    return out


def apply(settings: PipelineSettings) -> None:
    with psycopg.connect(settings.owner_conninfo()) as conn, conn.cursor() as cur:
        for role in role_specs(settings):
            upsert_role(cur, role)
        for statement in statements(settings.postgres_db, RoleNames.from_settings(settings)):
            cur.execute(statement)
    log.info("roles_and_grants_applied", database=settings.postgres_db)


def main() -> None:
    settings = PipelineSettings()  # values come from .env / the environment
    configure_logging(settings.log_level)
    apply(settings)


if __name__ == "__main__":
    main()
