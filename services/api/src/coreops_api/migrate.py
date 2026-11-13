"""Run the Alembic migrations for the app schema, as coreops_migrator."""

from pathlib import Path

import structlog
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine

log = structlog.get_logger(__name__)

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def upgrade(migrator_url: str, app_role: str, revision: str = "head") -> None:
    """Upgrade the app schema. `app_role` is the role the migrations grant table access to."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.attributes["app_role"] = app_role
    engine = create_engine(migrator_url)
    try:
        with engine.begin() as conn:
            config.attributes["connection"] = conn
            command.upgrade(config, revision)
    finally:
        engine.dispose()
    log.info("migrations_applied", revision=revision, app_role=app_role)
