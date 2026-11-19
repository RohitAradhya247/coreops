"""Run a checked query as a chat login (docs/plans/phase-4.md, section 2).

The connection is the scope's own login (read-only sessions, 10 s statement timeout, chat views
only); this module adds a read-only transaction and fetches at most FETCH_LIMIT rows. Errors come
back as QueryFailedError with a stable code and a message safe to show or to send to the SQL writer:
the database's own text is limited to its primary message, never its detail or hint.
"""

import time
from dataclasses import dataclass
from typing import Any

import psycopg
import structlog
from psycopg import errors

from coreops_core.sqlsafe.checker import FETCH_LIMIT, ROW_LIMIT, CheckedQuery

log = structlog.get_logger(__name__)


@dataclass(frozen=True)
class QueryResult:
    columns: list[str]
    rows: list[tuple[Any, ...]]  # at most ROW_LIMIT
    truncated: bool  # more rows existed than ROW_LIMIT
    duration_ms: float


class QueryFailedError(RuntimeError):
    """code: timeout | db_denied | db_error. `retryable`: worth one repair attempt."""

    def __init__(self, code: str, message: str, *, retryable: bool) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


def run_checked(conninfo: str, query: CheckedQuery) -> QueryResult:
    started = time.perf_counter()
    try:
        with psycopg.connect(conninfo, connect_timeout=5) as conn:
            conn.read_only = True
            with conn.cursor() as cur:
                # No parameters: the SQL carries its own literals, so % is not a placeholder.
                cur.execute(query.sql.encode())
                columns = [d.name for d in cur.description or []]
                fetched = cur.fetchmany(FETCH_LIMIT)
            conn.rollback()
    except errors.QueryCanceled as exc:
        raise QueryFailedError(
            "timeout",
            "That query took too long. Try a narrower date range or fewer groups.",
            retryable=False,
        ) from exc
    except errors.InsufficientPrivilege as exc:
        # The checker should have refused this first: a gap in the checker, logged loudly.
        log.error("chat_sql_db_denied", sqlstate=exc.sqlstate)
        raise QueryFailedError(
            "db_denied", "That data is not available to your role.", retryable=False
        ) from exc
    except psycopg.Error as exc:
        primary = exc.diag.message_primary if exc.diag else None
        message = (primary or type(exc).__name__)[:200]
        raise QueryFailedError(
            "db_error", f"The database refused the query: {message}", retryable=True
        ) from exc
    duration_ms = (time.perf_counter() - started) * 1000
    return QueryResult(
        columns=columns,
        rows=list(fetched[:ROW_LIMIT]),
        truncated=len(fetched) > ROW_LIMIT,
        duration_ms=round(duration_ms, 1),
    )
