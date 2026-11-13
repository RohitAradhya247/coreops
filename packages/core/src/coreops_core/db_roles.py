"""CoreOps Postgres roles, schemas and grants. Safe to apply any number of times.

One definition, used by `make db-roles` (coreops_pipelines.roles) and by the API's setup command
(coreops_api.setup, the docker-compose `setup` service).

Roles (real names by default; the tests pass coreops_test_* names, because roles are cluster-wide):
- dbt       coreops_dbt         owns raw, staging, intermediate, marts. Loader and dbt.
- app       coreops_app         SELECT on marts; USAGE on app, plus the table grants the migrations
                                give it (users, audit_log). No DDL anywhere. Used by the API.
- chatbot   coreops_chatbot_ro  SELECT on marts only, read-only sessions, 10 s timeout. Phase 4.
- migrator  coreops_migrator    owns the app schema and its tables; runs the Alembic migrations.

The owner role (POSTGRES_USER) applies this and does nothing else.
"""

from dataclasses import dataclass

import psycopg
import structlog
from psycopg import sql

log = structlog.get_logger(__name__)

WAREHOUSE_SCHEMAS = ("raw", "staging", "intermediate", "marts")
APP_SCHEMA = "app"
CHATBOT_STATEMENT_TIMEOUT = "10s"
APP_STATEMENT_TIMEOUT = "15s"


@dataclass(frozen=True)
class RoleNames:
    dbt: str = "coreops_dbt"
    app: str = "coreops_app"
    chatbot: str = "coreops_chatbot_ro"
    migrator: str = "coreops_migrator"


@dataclass(frozen=True)
class RolePasswords:
    """Plain strings: callers take them from SecretStr settings and never log them."""

    dbt: str
    app: str
    chatbot: str
    migrator: str


def upsert_role(cur: psycopg.Cursor[tuple[object, ...]], name: str, password: str) -> None:
    """CREATE the role, or ALTER it if it exists, so the password always matches .env."""
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (name,))
    verb = "ALTER" if cur.fetchone() else "CREATE"
    # Utility statements can't take bind parameters; Literal quotes the value safely.
    cur.execute(
        sql.SQL("{} ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {}").format(
            sql.SQL(verb), sql.Identifier(name), sql.Literal(password)
        )
    )
    log.info("role_upserted", role=name, action=verb.lower())


def statements(database: str, names: RoleNames) -> list[sql.Composed]:
    """Every schema, ownership and grant statement, in order. All are idempotent."""
    ident = sql.Identifier
    db = ident(database)
    dbt, app, bot, mig = (ident(n) for n in (names.dbt, names.app, names.chatbot, names.migrator))
    out: list[sql.Composed] = [
        # Nobody gets database-wide extras by default; each role is granted what it needs.
        sql.SQL("REVOKE TEMPORARY ON DATABASE {} FROM PUBLIC").format(db),
        sql.SQL("GRANT CONNECT ON DATABASE {} TO {}, {}, {}, {}").format(db, dbt, app, bot, mig),
        sql.SQL("GRANT TEMPORARY ON DATABASE {} TO {}, {}").format(db, dbt, app),
    ]
    for schema in WAREHOUSE_SCHEMAS:
        s = ident(schema)
        out += [
            sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(s),
            sql.SQL("ALTER SCHEMA {} OWNER TO {}").format(s, dbt),
        ]
    marts, app_schema = ident("marts"), ident(APP_SCHEMA)
    out += [
        # The app schema belongs to the migrator. The API role may use it but not create in it.
        sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(app_schema),
        sql.SQL("ALTER SCHEMA {} OWNER TO {}").format(app_schema, mig),
        sql.SQL("REVOKE ALL ON SCHEMA {} FROM PUBLIC").format(app_schema),
        sql.SQL("REVOKE CREATE ON SCHEMA {} FROM {}").format(app_schema, app),
        sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(app_schema, app),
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
        sql.SQL("ALTER ROLE {} SET statement_timeout = {}").format(
            app, sql.Literal(APP_STATEMENT_TIMEOUT)
        ),
    ]
    return out


def apply(owner_conninfo: str, database: str, names: RoleNames, passwords: RolePasswords) -> None:
    """Create or update every role, then apply every schema and grant statement."""
    pairs = (
        (names.dbt, passwords.dbt),
        (names.app, passwords.app),
        (names.chatbot, passwords.chatbot),
        (names.migrator, passwords.migrator),
    )
    with psycopg.connect(owner_conninfo) as conn, conn.cursor() as cur:
        for name, password in pairs:
            upsert_role(cur, name, password)
        for statement in statements(database, names):
            cur.execute(statement)
    log.info("roles_and_grants_applied", database=database)
