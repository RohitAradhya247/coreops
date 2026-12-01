"""Do the API's connections fit what Postgres allows? Checked at startup (Phase 4.5).

The budget, for one API process:
- the app login (coreops_app) can open at most db_pool_size + db_max_overflow pooled
  connections, plus one direct connection per chatbot question in flight (the RAG search);
- each chat login (coreops_chat_*) is capped by its own role limit (5 each);
- dbt, the migrator and admin tools need headroom (db_connection_headroom; dbt runs 4 threads).
The sum must fit in max_connections minus the slots Postgres reserves, and the app's own share
must fit in the app role's connection limit, if it has one.
"""

from dataclasses import dataclass

import structlog
from sqlalchemy import Engine, text

log = structlog.get_logger("coreops_api.connection_budget")

ROLE_LIMITS_SQL = text(
    """
    SELECT
      current_setting('max_connections')::int AS max_connections,
      current_setting('superuser_reserved_connections')::int
        + coalesce(current_setting('reserved_connections', true)::int, 0) AS reserved,
      (SELECT rolconnlimit FROM pg_roles WHERE rolname = current_user) AS app_limit,
      coalesce(
        (SELECT sum(rolconnlimit) FROM pg_roles
          WHERE rolname = ANY(:chat_roles) AND rolconnlimit >= 0),
        0
      )::int AS chat_limits
    """
)


@dataclass(frozen=True)
class Budget:
    """The numbers the check works from."""

    pool_size: int
    max_overflow: int
    chat_in_flight: int
    headroom: int
    max_connections: int
    reserved: int
    app_limit: int
    """The app role's rolconnlimit; -1 means no limit."""
    chat_limits: int
    """The sum of the chat roles' limits."""

    @property
    def app_connections(self) -> int:
        return self.pool_size + self.max_overflow + self.chat_in_flight

    @property
    def total(self) -> int:
        return self.app_connections + self.chat_limits + self.headroom

    @property
    def available(self) -> int:
        return self.max_connections - self.reserved


def budget_problems(b: Budget) -> list[str]:
    """What doesn't fit, in words. Empty when the budget fits."""
    problems = []
    if b.app_limit >= 0 and b.app_connections > b.app_limit:
        problems.append(
            f"the app login may open {b.app_connections} connections "
            f"(pool {b.pool_size} + overflow {b.max_overflow} + {b.chat_in_flight} chat), "
            f"but its role allows {b.app_limit}"
        )
    if b.total > b.available:
        problems.append(
            f"the API, chat logins and headroom need {b.total} connections "
            f"(app {b.app_connections} + chat roles {b.chat_limits} + headroom {b.headroom}), "
            f"but Postgres allows {b.available} "
            f"(max_connections {b.max_connections} - reserved {b.reserved})"
        )
    return problems


def read_budget(
    engine: Engine,
    pool_size: int,
    max_overflow: int,
    chat_in_flight: int,
    headroom: int,
    chat_roles: list[str],
) -> Budget:
    """The limits Postgres reports for this login and the configured chat logins."""
    with engine.connect() as conn:
        row = conn.execute(ROLE_LIMITS_SQL, {"chat_roles": chat_roles}).one()
    return Budget(
        pool_size=pool_size,
        max_overflow=max_overflow,
        chat_in_flight=chat_in_flight,
        headroom=headroom,
        max_connections=row.max_connections,
        reserved=row.reserved,
        app_limit=row.app_limit,
        chat_limits=row.chat_limits,
    )


def check_connection_budget(budget: Budget) -> None:
    """Refuse to start when the pool can't fit; log the numbers when it does."""
    problems = budget_problems(budget)
    if problems:
        log.error("connection_budget_exceeded", problems=problems)
        raise RuntimeError("Connection budget exceeded: " + "; ".join(problems))
    log.info(
        "connection_budget_ok",
        app=budget.app_connections,
        total=budget.total,
        available=budget.available,
    )
