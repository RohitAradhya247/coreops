"""FastAPI application factory.

Run with: uvicorn --factory coreops_api.main:create_app
"""

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from coreops_api.chat.service import build_chat_service
from coreops_api.config import Settings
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
    )
    app.state.settings = settings
    app.state.engine = build_engine(settings.database_url.get_secret_value())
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
