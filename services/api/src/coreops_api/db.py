"""Database engine creation and the FastAPI dependency that hands it to routes."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import Connection, Engine, create_engine


def build_engine(
    database_url: str, pool_size: int = 5, max_overflow: int = 10, pool_timeout: float = 10.0
) -> Engine:
    """Create a SQLAlchemy engine. Connections are opened lazily, on first use.

    At most pool_size + max_overflow connections; a request that can't get one within
    pool_timeout seconds fails rather than waiting indefinitely.
    """
    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=pool_timeout,
        connect_args={"connect_timeout": 3},
    )


def get_engine(request: Request) -> Engine:
    """FastAPI dependency: the engine created in create_app()."""
    engine: Engine = request.app.state.engine
    return engine


@contextmanager
def read_only(engine: Engine) -> Iterator[Connection]:
    """One connection in a READ ONLY transaction, for a route to open and close itself.

    The role can't write to marts anyway; read-only is a second lock on the same door.

    Why not a FastAPI dependency with yield (Phase 2 to 4 used one): FastAPI runs a sync
    dependency's setup and teardown in thread-pool calls of their own, so the connection was
    checked out in one worker thread and returned in another, after the response. Under load
    every worker thread could be blocked waiting for a pooled connection while the connections
    waited for a free thread to be returned: a deadlock that showed as audit-write timeouts
    (Phase 4.5, tests/test_pool.py). Opened and closed here, inside the route function, a
    connection is always returned by the thread that holds it.
    """
    with engine.connect().execution_options(postgresql_readonly=True) as conn:
        yield conn


ReadEngine = Annotated[Engine, Depends(get_engine)]
