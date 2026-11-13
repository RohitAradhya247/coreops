"""Database engine creation and the FastAPI dependency that hands it to routes."""

from fastapi import Request
from sqlalchemy import Engine, create_engine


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
