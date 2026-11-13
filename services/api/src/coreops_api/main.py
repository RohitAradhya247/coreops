"""FastAPI application factory.

Run with: uvicorn --factory coreops_api.main:create_app
"""

import time
from collections.abc import Awaitable, Callable

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from coreops_api.config import Settings
from coreops_api.db import build_engine
from coreops_api.routes import health
from coreops_core.logging import configure_logging

log = structlog.get_logger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Tests pass their own Settings; production reads the environment."""
    settings = settings or Settings()  # values come from the environment
    configure_logging(settings.log_level)
    settings.refuse_placeholder_secrets()

    app = FastAPI(title="CoreOps API", version="0.0.1")
    app.state.settings = settings
    app.state.engine = build_engine(settings.database_url.get_secret_value())

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET"],
        allow_headers=["*"],
    )
    app.middleware("http")(log_requests)
    app.include_router(health.router)

    log.info("app_created", cors_origins=settings.cors_origin_list)
    return app


async def log_requests(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Log one structured line per request: method, path, status, duration."""
    start = time.perf_counter()
    response = await call_next(request)
    log.info(
        "request",
        method=request.method,
        path=request.url.path,
        status=response.status_code,
        duration_ms=round((time.perf_counter() - start) * 1000, 1),
    )
    return response
