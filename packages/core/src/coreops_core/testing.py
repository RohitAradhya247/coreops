"""Constants and helpers shared by the database tests of every package.

Only tests import this module. The pytest fixtures built on it live in the repo-root
`conftest.py`, so the API and pipelines suites share one test-role setup instead of two copies.
"""

from dataclasses import asdict, dataclass
from urllib.parse import unquote, urlsplit

from coreops_core.db_roles import RoleNames, RolePasswords

# Roles are cluster-wide, so the DB tests create and use their own roles and never touch the
# real ones. test_real_roles_untouched (pipelines/tests) runs last and proves it.
TEST_ROLE_NAMES = RoleNames(
    dbt="coreops_test_dbt",
    app="coreops_test_app",
    migrator="coreops_test_migrator",
    chat_exec="coreops_test_chat_exec",
    chat_support="coreops_test_chat_support",
    chat_analyst="coreops_test_chat_analyst",
    retired_chatbot="coreops_test_chatbot_ro",
)
TEST_ROLE_PASSWORDS = RolePasswords(
    dbt="test-dbt-pw",
    app="test-app-pw",
    migrator="test-migrator-pw",
    chat_exec="test-chat-exec-pw",
    chat_support="test-chat-support-pw",
    chat_analyst="test-chat-analyst-pw",
)
REAL_ROLE_NAMES: tuple[str, ...] = tuple(asdict(RoleNames()).values())


@dataclass(frozen=True)
class PgServer:
    """The Postgres server named by TEST_DATABASE_URL, connected to as its owner role."""

    host: str
    port: int
    user: str
    password: str
    database: str

    @classmethod
    def from_url(cls, url: str) -> "PgServer":
        parts = urlsplit(url.replace("postgresql+psycopg://", "postgresql://"))
        return cls(
            host=parts.hostname or "localhost",
            port=parts.port or 5432,
            user=unquote(parts.username or ""),
            password=unquote(parts.password or ""),
            database=parts.path.lstrip("/"),
        )

    def conninfo(
        self, dbname: str | None = None, user: str | None = None, password: str | None = None
    ) -> str:
        """libpq string; the owner role and the main database unless told otherwise."""
        return (
            f"host={self.host} port={self.port} dbname={dbname or self.database} "
            f"user={user or self.user} password={password or self.password}"
        )

    def url(self, dbname: str, user: str, password: str) -> str:
        """SQLAlchemy URL (psycopg 3) for another role on another database of this server."""
        return f"postgresql+psycopg://{user}:{password}@{self.host}:{self.port}/{dbname}"


def catalog_view_statements(rows: int = 0) -> list[str]:
    """CREATE OR REPLACE VIEW for every chat view, with the catalog's columns and types.

    For DB tests only (run as the dbt test role): `rows` synthetic rows per view, built from
    generate_series, so grants, the executor and the row limit can be tested without dbt.
    """
    from coreops_core.chat_access import CHAT_SCHEMA, VIEWS

    values = {
        "text": "'v' || g",
        "date": "date '2018-01-01' + g",
        "timestamp": "timestamp '2018-01-01' + g * interval '1 hour'",
        "bigint": "g::bigint",
        "integer": "g::integer",
        "numeric": "g::numeric",
        "boolean": "g % 2 = 0",
    }
    out: list[str] = []
    for view in VIEWS:
        columns = ", ".join(f"({values[c.type]})::{c.type} AS {c.name}" for c in view.columns)
        out.append(
            f"CREATE OR REPLACE VIEW {CHAT_SCHEMA}.{view.name} AS "
            f"SELECT {columns} FROM generate_series(1, {int(rows)}) AS g"
        )
    return out
