"""Database engine creation and the FastAPI dependency that hands it to routes."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import Connection, Engine, create_engine


def build_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy engine. Connections are opened lazily, on first use."""
    return create_engine(
        database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 3},
    )


def get_engine(request: Request) -> Engine:
    """FastAPI dependency: the engine created in create_app()."""
    engine: Engine = request.app.state.engine
    return engine


def read_connection(request: Request) -> Iterator[Connection]:
    """FastAPI dependency: one connection per request, in a READ ONLY transaction.

    The role can't write to marts anyway; read-only is a second lock on the same door.
    """
    engine: Engine = request.app.state.engine
    with engine.connect().execution_options(postgresql_readonly=True) as conn:
        yield conn


ReadConn = Annotated[Connection, Depends(read_connection)]
