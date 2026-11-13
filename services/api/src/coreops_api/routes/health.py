"""Health endpoints. Public by design: container healthchecks and cloud probes call them."""

from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from coreops_api.db import get_engine

router = APIRouter(tags=["health"])
log = structlog.get_logger(__name__)


class HealthResponse(BaseModel):
    status: str


@router.get("/health")
def health() -> HealthResponse:
    """Liveness: the API process is up and serving requests."""
    return HealthResponse(status="ok")


@router.get("/health/db")
def health_db(response: Response, engine: Annotated[Engine, Depends(get_engine)]) -> HealthResponse:
    """Readiness: the API can reach Postgres and run a trivial query."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        log.warning("db_health_failed", error=type(exc).__name__)
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthResponse(status="unavailable")
    return HealthResponse(status="ok")
