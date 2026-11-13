"""The outermost request middleware: request id, audit row, security headers, request log line.

Audit rule (approved 2026-11-13): every request except health probes, docs and CORS preflights
gets one row in app.audit_log, written after the route returns and before the response leaves.
If that insert fails, the client gets 503 and none of the data: nothing leaves unaudited.
"""

import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from ipaddress import ip_address
from typing import Any

import structlog
from fastapi import Request, Response
from sqlalchemy import Engine, insert
from starlette.concurrency import run_in_threadpool

from coreops_api.app_tables import audit_log
from coreops_api.auth.users import User
from coreops_api.errors import error_response

log = structlog.get_logger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"
NOT_AUDITED_PREFIXES = ("/health", "/docs", "/redoc", "/openapi.json")
MAX_PARAM_KEYS = 30
MAX_PARAM_CHARS = 200
MAX_USER_AGENT_CHARS = 256
SECURITY_HEADERS = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"}


def is_audited(request: Request) -> bool:
    return request.method != "OPTIONS" and not request.url.path.startswith(NOT_AUDITED_PREFIXES)


def incoming_request_id(request: Request) -> uuid.UUID:
    """Reuse a caller's X-Request-ID if it is a UUID; otherwise make a new one."""
    raw = request.headers.get(REQUEST_ID_HEADER, "")
    try:
        return uuid.UUID(raw)
    except ValueError:
        return uuid.uuid4()


def _valid_ip(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return str(ip_address(value.strip()))
    except ValueError:
        return None


def client_ip(request: Request, trusted_proxies: frozenset[str]) -> str | None:
    """The socket peer, or, when the peer is a trusted proxy, the nearest untrusted address in
    X-Forwarded-For. None when the peer isn't an IP address (e.g. the test client)."""
    peer = _valid_ip(request.client.host if request.client else None)
    if peer is None or peer not in trusted_proxies:
        return peer
    hops = [h for h in request.headers.get("X-Forwarded-For", "").split(",") if h.strip()]
    for hop in reversed(hops):
        address = _valid_ip(hop)
        if address and address not in trusted_proxies:
            return address
    return peer


def route_template(request: Request) -> str:
    """The matched route's path template (/v1/orders/{order_id}), not the raw URL.

    The router stores the matched route in the scope; with no match (a 404) the raw path is
    kept instead, cut to a safe length."""
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    return str(path) if path else request.url.path[:MAX_PARAM_CHARS]


def bounded_params(items: list[tuple[str, str]]) -> dict[str, Any]:
    """Query or path parameters as sent, bounded in size. They never carry secrets: the only
    credentials (login form, bearer token) travel in the body and headers, which are not stored."""
    out: dict[str, Any] = {}
    for key, value in items[:MAX_PARAM_KEYS]:
        out.setdefault(key[:MAX_PARAM_CHARS], []).append(value[:MAX_PARAM_CHARS])
    return {k: v[0] if len(v) == 1 else v for k, v in out.items()}


@dataclass(frozen=True)
class AuditRecord:
    request_id: uuid.UUID
    event: str
    user_id: uuid.UUID | None
    user_email: str | None
    role: str | None
    method: str
    route: str
    path_params: dict[str, Any]
    query_params: dict[str, Any]
    status_code: int
    duration_ms: float
    client_ip: str | None
    user_agent: str | None


def default_event(status_code: int) -> str:
    if status_code == 401:
        return "auth_failed"
    if status_code == 403:
        return "access_denied"
    return "api_request"


def build_audit_record(
    request: Request,
    request_id: uuid.UUID,
    status_code: int,
    duration_ms: float,
    trusted_proxies: frozenset[str],
) -> AuditRecord:
    state = request.state
    user: User | None = getattr(state, "user", None)
    agent = request.headers.get("User-Agent")
    return AuditRecord(
        request_id=request_id,
        event=getattr(state, "audit_event", None) or default_event(status_code),
        user_id=user.id if user else None,
        user_email=user.email if user else getattr(state, "audit_email", None),
        role=user.role.value if user else None,
        method=request.method,
        route=route_template(request),
        path_params=bounded_params(list(request.path_params.items())),
        query_params=bounded_params(request.query_params.multi_items()),
        status_code=status_code,
        duration_ms=duration_ms,
        client_ip=client_ip(request, trusted_proxies),
        user_agent=agent[:MAX_USER_AGENT_CHARS] if agent else None,
    )


def write_audit(engine: Engine, record: AuditRecord) -> None:
    with engine.begin() as conn:
        conn.execute(insert(audit_log).values(**record.__dict__))


async def request_context(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request_id = incoming_request_id(request)
    request.state.request_id = request_id
    structlog.contextvars.bind_contextvars(request_id=str(request_id))
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        log.exception("unhandled_error", method=request.method, path=request.url.path)
        response = error_response(request, 500, "internal_error", "Something went wrong.")
    duration_ms = round((time.perf_counter() - start) * 1000, 1)

    if is_audited(request):
        settings = request.app.state.settings
        record = build_audit_record(
            request, request_id, response.status_code, duration_ms, settings.trusted_proxy_list
        )
        try:
            await run_in_threadpool(write_audit, request.app.state.engine, record)
        except Exception as exc:
            log.error("audit_write_failed", error_type=type(exc).__name__)
            response = error_response(
                request, 503, "audit_unavailable", "The request could not be recorded. Try again."
            )

    response.headers[REQUEST_ID_HEADER] = str(request_id)
    response.headers.update(SECURITY_HEADERS)
    if request.url.path.startswith("/v1/"):
        response.headers["Cache-Control"] = "no-store"
    log.info(
        "request",
        method=request.method,
        path=request.url.path,
        status=response.status_code,
        duration_ms=duration_ms,
    )
    structlog.contextvars.unbind_contextvars("request_id")
    return response
