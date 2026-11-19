"""Every route against every role, built from the app's own route table.

A route that is missing from EXPECTED, or whose declared permission differs from it, fails here,
and so does any route outside PUBLIC/AUTHENTICATED_ONLY that has no require(...) dependency. So
a new endpoint can't ship unprotected, or with a quietly changed permission.
"""

from typing import Any

import pytest
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from coreops_api.auth.deps import require
from coreops_api.auth.permissions import ROLE_PERMISSIONS, Permission
from coreops_api.auth.roles import Role
from coreops_api.main import create_app

from . import mart_fixture as fx
from .conftest import ApiTestDb, audit_rows, bearer, build_settings

P = Permission
PUBLIC = {("GET", "/health"), ("GET", "/health/db"), ("POST", "/v1/auth/login")}
AUTHENTICATED_ONLY = {("GET", "/v1/auth/me")}
EXPECTED: dict[tuple[str, str], Permission] = {
    ("GET", "/v1/meta/as-of"): P.META_READ,
    ("GET", "/v1/sales/daily"): P.SALES_READ,
    ("GET", "/v1/sales/by-category-state"): P.SALES_READ,
    ("GET", "/v1/orders"): P.ORDERS_READ,
    ("GET", "/v1/orders/{order_id}"): P.ORDERS_READ,
    ("GET", "/v1/order-items"): P.ORDERS_READ,
    ("GET", "/v1/deliveries"): P.ORDERS_READ,
    ("GET", "/v1/deliveries/summary"): P.SUMMARY_READ,
    ("GET", "/v1/reviews"): P.REVIEWS_READ,
    ("GET", "/v1/reviews/summary"): P.SUMMARY_READ,
    ("GET", "/v1/customers"): P.CUSTOMERS_READ,
    ("GET", "/v1/customers/{customer_unique_id}"): P.CUSTOMERS_READ,
    ("GET", "/v1/sellers"): P.SELLERS_READ,
    ("GET", "/v1/sellers/{seller_id}"): P.SELLERS_READ,
    ("GET", "/v1/products"): P.CATALOG_READ,
    ("GET", "/v1/dates"): P.CATALOG_READ,
    ("GET", "/v1/admin/audit-log"): P.AUDIT_READ,
    ("GET", "/v1/admin/users"): P.USERS_READ,
    ("GET", "/v1/admin/chat-turns"): P.AUDIT_READ,
    ("POST", "/v1/chat/ask"): P.CHAT_USE,
    ("GET", "/v1/chat/history"): P.CHAT_USE,
    ("GET", "/v1/docs"): P.CHAT_USE,
    ("GET", "/v1/docs/{slug}"): P.CHAT_USE,
}
SAMPLE_PATH_PARAMS = {
    "order_id": fx.ORDER_IDS["o2"],
    "customer_unique_id": fx.CUSTOMER_IDS["o2"],
    "seller_id": fx.SP_SELLER,
    "slug": "refund-policy",
}
# Chat routes: an allowed role must get past the permission check; what comes back depends on
# the chatbot's own setup (503 chat_unconfigured here, 404 for a document not indexed, 422 for a
# missing body). test_chat_api.py tests them with the chatbot configured.
CHAT_ROUTES = {("POST", "/v1/chat/ask"), ("GET", "/v1/docs/{slug}")}


def required_permissions(dependant: Dependant) -> set[Permission]:
    found: set[Permission] = set()
    for sub in dependant.dependencies:
        if isinstance(sub.call, require):
            found.add(sub.call.permission)
        found |= required_permissions(sub)
    return found


def api_routes(routes: list[Any]) -> list[APIRoute]:
    """Every APIRoute, including those inside included routers (FastAPI wraps an included
    router; its `original_router` holds the routes, already carrying the router's prefix)."""
    found: list[APIRoute] = []
    for route in routes:
        if isinstance(route, APIRoute):
            found.append(route)
        elif hasattr(route, "original_router"):
            found += api_routes(route.original_router.routes)
    return found


def app_routes() -> dict[tuple[str, str], set[Permission]]:
    app = create_app(build_settings())
    routes: dict[tuple[str, str], set[Permission]] = {}
    for route in api_routes(list(app.routes)):
        for method in route.methods or set():
            routes[(method, route.path)] = required_permissions(route.dependant)
    assert len(routes) > 10, "route discovery found too few routes"
    return routes


def test_every_route_is_classified_and_protected_as_expected() -> None:
    routes = app_routes()
    assert set(routes) == PUBLIC | AUTHENTICATED_ONLY | set(EXPECTED)
    for key, permissions in routes.items():
        if key in PUBLIC or key in AUTHENTICATED_ONLY:
            assert permissions == set(), key
        else:
            assert permissions == {EXPECTED[key]}, key


def concrete(path: str) -> str:
    return path.format(**SAMPLE_PATH_PARAMS)


CASES = [(key, role) for key in sorted(EXPECTED) for role in Role]


@pytest.mark.parametrize(("key", "role"), CASES, ids=[f"{k[1]}-{r.value}" for k, r in CASES])
def test_route_by_role(
    client: TestClient, tokens: dict[Role, str], key: tuple[str, str], role: Role
) -> None:
    method, path = key
    response = client.request(method, concrete(path), headers=bearer(tokens[role]))
    allowed = EXPECTED[key] in ROLE_PERMISSIONS[role]
    if allowed and key in CHAT_ROUTES:
        assert response.status_code in (200, 404, 422, 503), response.text
        return
    expected_status = 200 if allowed else 403
    assert response.status_code == expected_status, response.text
    if not allowed:
        assert response.json()["error"]["code"] == "forbidden"


@pytest.mark.parametrize("key", sorted(EXPECTED | {k: P.META_READ for k in AUTHENTICATED_ONLY}))
def test_every_protected_route_needs_a_token(client: TestClient, key: tuple[str, str]) -> None:
    method, path = key
    response = client.request(method, concrete(path))
    assert response.status_code == 401


def test_forbidden_requests_are_audited_as_access_denied(
    api_db: ApiTestDb, client: TestClient, tokens: dict[Role, str]
) -> None:
    response = client.get("/v1/sales/daily", headers=bearer(tokens[Role.SUPPORT]))
    assert response.status_code == 403
    rows: list[dict[str, Any]] = audit_rows(
        api_db, "request_id = %s::uuid", (response.headers["X-Request-ID"],)
    )
    assert [(r["event"], r["role"], r["route"]) for r in rows] == [
        ("access_denied", "support", "/v1/sales/daily")
    ]
