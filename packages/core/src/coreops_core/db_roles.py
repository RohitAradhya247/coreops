"""CoreOps Postgres roles, schemas and grants. Safe to apply any number of times.

One definition, used by `make db-roles` (coreops_pipelines.roles) and by the API's setup command
(coreops_api.setup, the docker-compose `setup` service).

Roles (real names by default; the tests pass coreops_test_* names, because roles are cluster-wide):
- dbt           coreops_dbt           owns raw, staging, intermediate, marts, chat. Loader and dbt.
- app           coreops_app           SELECT on marts; USAGE on app, plus the table grants the
                                      migrations give it. No DDL anywhere. Used by the API.
- migrator      coreops_migrator      owns the app and rag schemas; runs the migrations and
                                      `make rag-index`.
- chat_exec     coreops_chat_exec     The chatbot's three read-only logins (Phase 4), one per data
- chat_support  coreops_chat_support  scope. USAGE on `chat` only, plus the column grants from
- chat_analyst  coreops_chat_analyst  coreops_core.chat_access. Read-only sessions, 10 s timeout,
                                      search_path chat, no role memberships, 5 connections.

Phase 1's single chatbot role (coreops_chatbot_ro, SELECT on all of marts) is retired in Phase 4:
`apply` drops what it owns and its grants in this database, then drops the role if it can.

The owner role (POSTGRES_USER) applies this and does nothing else.
"""

from dataclasses import dataclass

import psycopg
import structlog
from psycopg import errors, sql

from coreops_core.chat_access import CHAT_SCHEMA, VIEWS, Scope, grant_statements

log = structlog.get_logger(__name__)

WAREHOUSE_SCHEMAS = ("raw", "staging", "intermediate", "marts", CHAT_SCHEMA)
APP_SCHEMA = "app"
RAG_SCHEMA = "rag"
CHAT_STATEMENT_TIMEOUT = "10s"
CHAT_IDLE_IN_TRANSACTION_TIMEOUT = "15s"
CHAT_CONNECTION_LIMIT = 5
APP_STATEMENT_TIMEOUT = "15s"


@dataclass(frozen=True)
class RoleNames:
    dbt: str = "coreops_dbt"
    app: str = "coreops_app"
    migrator: str = "coreops_migrator"
    chat_exec: str = "coreops_chat_exec"
    chat_support: str = "coreops_chat_support"
    chat_analyst: str = "coreops_chat_analyst"
    # Phase 1's chatbot role, dropped by `apply` (kept here so the tests can name their own).
    retired_chatbot: str = "coreops_chatbot_ro"

    def chat_roles(self) -> dict[Scope, str]:
        return {
            Scope.EXEC: self.chat_exec,
            Scope.SUPPORT: self.chat_support,
            Scope.ANALYST: self.chat_analyst,
        }


@dataclass(frozen=True)
class RolePasswords:
    """Plain strings: callers take them from SecretStr settings and never log them."""

    dbt: str
    app: str
    migrator: str
    chat_exec: str
    chat_support: str
    chat_analyst: str


def upsert_role(
    cur: psycopg.Cursor[tuple[object, ...]],
    name: str,
    password: str,
    *,
    chat_login: bool = False,
) -> None:
    """CREATE the role, or ALTER it if it exists, so the password always matches .env.

    A chat login also gets NOINHERIT and a connection limit, so it can never act through another
    role's privileges and can't exhaust the server's connections.
    """
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (name,))
    verb = "ALTER" if cur.fetchone() else "CREATE"
    extra = (
        sql.SQL(" NOINHERIT CONNECTION LIMIT {}").format(sql.Literal(CHAT_CONNECTION_LIMIT))
        if chat_login
        else sql.SQL("")
    )
    # Utility statements can't take bind parameters; Literal quotes the value safely.
    cur.execute(
        sql.SQL("{} ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE{} PASSWORD {}").format(
            sql.SQL(verb), sql.Identifier(name), extra, sql.Literal(password)
        )
    )
    log.info("role_upserted", role=name, action=verb.lower())


def statements(database: str, names: RoleNames) -> list[sql.Composed]:
    """Every schema, ownership and grant statement, in order. All are idempotent."""
    ident = sql.Identifier
    db = ident(database)
    dbt, app, mig = (ident(n) for n in (names.dbt, names.app, names.migrator))
    chats = [ident(n) for n in names.chat_roles().values()]
    chat_list = sql.SQL(", ").join(chats)
    out: list[sql.Composed] = [
        # Nobody gets database-wide extras by default; each role is granted what it needs.
        sql.SQL("REVOKE TEMPORARY ON DATABASE {} FROM PUBLIC").format(db),
        sql.SQL("GRANT CONNECT ON DATABASE {} TO {}, {}, {}, {}").format(
            db, dbt, app, mig, chat_list
        ),
        sql.SQL("GRANT TEMPORARY ON DATABASE {} TO {}, {}").format(db, dbt, app),
    ]
    for schema in WAREHOUSE_SCHEMAS:
        s = ident(schema)
        out += [
            sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(s),
            sql.SQL("ALTER SCHEMA {} OWNER TO {}").format(s, dbt),
        ]
    marts, app_schema, chat = ident("marts"), ident(APP_SCHEMA), ident(CHAT_SCHEMA)
    out += [
        # The app schema belongs to the migrator. The API role may use it but not create in it.
        sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(app_schema),
        sql.SQL("ALTER SCHEMA {} OWNER TO {}").format(app_schema, mig),
        sql.SQL("REVOKE ALL ON SCHEMA {} FROM PUBLIC").format(app_schema),
        sql.SQL("REVOKE CREATE ON SCHEMA {} FROM {}").format(app_schema, app),
        sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(app_schema, app),
        # pgvector for the document embeddings (Phase 4). Not a trusted extension, so the owner
        # creates it here; the migrator then uses the type in the rag schema.
        sql.SQL("CREATE EXTENSION IF NOT EXISTS {}").format(ident("vector")),
        # The rag schema (document chunks, Phase 4) also belongs to the migrator; the API reads it.
        sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(ident(RAG_SCHEMA)),
        sql.SQL("ALTER SCHEMA {} OWNER TO {}").format(ident(RAG_SCHEMA), mig),
        sql.SQL("REVOKE ALL ON SCHEMA {} FROM PUBLIC").format(ident(RAG_SCHEMA)),
        sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(ident(RAG_SCHEMA), app),
        # Readers of marts (the API only): tables that exist now...
        sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(marts, app),
        sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA {} TO {}").format(marts, app),
        # ...and tables dbt creates later (dbt drops and recreates them on every run).
        sql.SQL(
            "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA {} GRANT SELECT ON TABLES TO {}"
        ).format(dbt, marts, app),
        sql.SQL("ALTER ROLE {} SET statement_timeout = {}").format(
            app, sql.Literal(APP_STATEMENT_TIMEOUT)
        ),
        # The chat schema: usage for the chat logins, column grants per view come separately
        # (apply_chat_grants). No default privileges here: they would grant whole views.
        sql.SQL("REVOKE ALL ON SCHEMA {} FROM PUBLIC").format(chat),
        sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(chat, chat_list),
    ]
    for role in chats:
        out += [
            sql.SQL("ALTER ROLE {} SET default_transaction_read_only = on").format(role),
            sql.SQL("ALTER ROLE {} SET statement_timeout = {}").format(
                role, sql.Literal(CHAT_STATEMENT_TIMEOUT)
            ),
            sql.SQL("ALTER ROLE {} SET idle_in_transaction_session_timeout = {}").format(
                role, sql.Literal(CHAT_IDLE_IN_TRANSACTION_TIMEOUT)
            ),
            sql.SQL("ALTER ROLE {} SET search_path = {}").format(role, chat),
        ]
    return out


def existing_chat_views(cur: psycopg.Cursor[tuple[object, ...]]) -> set[str]:
    cur.execute(
        "SELECT table_name FROM information_schema.views WHERE table_schema = %s", (CHAT_SCHEMA,)
    )
    return {str(row[0]) for row in cur.fetchall()}


def apply_chat_grants(conninfo: str, names: RoleNames) -> list[str]:
    """Grant each chat login exactly its columns of the chat views that exist now.

    Run as the owner (setup) or as the dbt role (after every dbt build, since dbt drops and
    recreates the views and their grants with them). Returns the chat views not built yet.
    """
    with psycopg.connect(conninfo) as conn, conn.cursor() as cur:
        built = existing_chat_views(cur)
        missing = sorted(v.name for v in VIEWS if v.name not in built)
        if built:
            for statement in grant_statements(names.chat_roles(), only=built):
                cur.execute(statement)
    if missing:
        log.warning("chat_views_not_built", missing=missing)
    log.info("chat_grants_applied", views=len(built), missing=len(missing))
    return missing


def retire_role(cur: psycopg.Cursor[tuple[object, ...]], name: str) -> None:
    """Remove a retired role's objects and grants in this database, then drop it if possible.

    DROP OWNED only reaches the current database, so DROP ROLE can fail if the role still has
    grants elsewhere on the cluster; that is logged and left (it then has nothing here).
    """
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (name,))
    if not cur.fetchone():
        return
    cur.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(name)))
    try:
        cur.execute("SAVEPOINT retire_role")
        cur.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(name)))
        cur.execute("RELEASE SAVEPOINT retire_role")
        log.info("role_retired", role=name)
    except errors.DependentObjectsStillExist:
        cur.execute("ROLLBACK TO SAVEPOINT retire_role")
        log.warning("role_retired_here_only", role=name, reason="grants in another database")


def apply(owner_conninfo: str, database: str, names: RoleNames, passwords: RolePasswords) -> None:
    """Create or update every role, retire Phase 1's chatbot role, apply schemas and grants."""
    pairs = (
        (names.dbt, passwords.dbt, False),
        (names.app, passwords.app, False),
        (names.migrator, passwords.migrator, False),
        (names.chat_exec, passwords.chat_exec, True),
        (names.chat_support, passwords.chat_support, True),
        (names.chat_analyst, passwords.chat_analyst, True),
    )
    with psycopg.connect(owner_conninfo) as conn, conn.cursor() as cur:
        for name, password, chat_login in pairs:
            upsert_role(cur, name, password, chat_login=chat_login)
        retire_role(cur, names.retired_chatbot)
        for statement in statements(database, names):
            cur.execute(statement)
    apply_chat_grants(owner_conninfo, names)
    log.info("roles_and_grants_applied", database=database)
