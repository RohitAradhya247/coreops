"""FastAPI application factory.

Run with: uvicorn --factory coreops_api.main:create_app
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import make_url
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from coreops_api.chat.service import build_chat_service
from coreops_api.config import Settings
from coreops_api.connection_budget import check_connection_budget, read_budget
from coreops_api.db import build_engine
from coreops_api.errors import install_error_handlers
from coreops_api.request_context import REQUEST_ID_HEADER, request_context
from coreops_api.routes import (
    admin,
    auth,
    catalog,
    chat,
    customers_sellers,
    deliveries,
    health,
    meta,
    orders,
    reviews,
    sales,
)
from coreops_core.logging import configure_logging

log = structlog.get_logger(__name__)

API_DESCRIPTION = """
Read API over the CoreOps marts (Olist data), and the CoreOps chatbot. Log in at
`POST /v1/auth/login`, then send the token as `Authorization: Bearer <token>`. Every data
response under `/v1` reports the window and maturity rule it applied in `scope`; every chatbot
answer reports the rules it applied in `rules_applied`.
"""


def startup_check(app: FastAPI) -> None:
    """At startup: the pool must fit Postgres's limits (connection_budget.py)."""
    settings: Settings = app.state.settings
    try:
        budget = read_budget(
            app.state.engine,
            settings.db_pool_size,
            settings.db_max_overflow,
            settings.db_chat_in_flight,
            settings.db_connection_headroom,
            chat_roles=[
                name
                for url in (
                    settings.chat_exec_database_url,
                    settings.chat_support_database_url,
                    settings.chat_analyst_database_url,
                )
                if url is not None and (name := make_url(url.get_secret_value()).username)
            ],
        )
    except SQLAlchemyError as exc:
        # The API still starts without a database (/health reports it); the check runs when
        # the database is reachable at startup, which compose and Azure ensure.
        log.warning("connection_budget_unchecked", error_type=type(exc).__name__)
        return
    check_connection_budget(budget)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await run_in_threadpool(startup_check, app)
    yield
    app.state.engine.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Tests pass their own Settings; production reads the environment."""
    settings = settings or Settings()  # values come from the environment
    configure_logging(settings.log_level)
    settings.refuse_placeholder_secrets()

    docs = settings.api_docs_enabled
    app = FastAPI(
        title="CoreOps API",
        version="0.4.0",
        description=API_DESCRIPTION,
        docs_url="/docs" if docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs else None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = build_engine(
        settings.database_url.get_secret_value(),
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout_seconds,
    )
    app.state.chat = build_chat_service(settings)

    install_error_handlers(app)
    # Middleware added last runs first. CORS is outermost so even request_context's own 500/503
    # responses carry CORS headers; preflights are answered by CORS and never audited.
    app.middleware("http")(request_context)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
        allow_credentials=False,
        expose_headers=[REQUEST_ID_HEADER],
        max_age=600,
    )

    for router in (
        health.router,
        auth.router,
        meta.router,
        sales.router,
        orders.router,
        deliveries.router,
        reviews.router,
        customers_sellers.router,
        catalog.router,
        chat.router,
        admin.router,
    ):
        app.include_router(router)

    log.info("app_created", cors_origins=settings.cors_origin_list, docs_enabled=docs)
    return app
