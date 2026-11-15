"""Filters, validation, paging, sorting and 404s on the mart endpoints."""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coreops_api.auth.roles import Role
from coreops_api.setup import apply_roles, run_migrations, seed_users
from coreops_core.testing import PgServer

from . import mart_fixture as fx
from .conftest import ApiTestDb, bearer, new_client, setup_settings_for


def call(client: TestClient, tokens: dict[Role, str], path: str, **params: str | int | bool) -> Any:
    return client.get(path, params=params, headers=bearer(tokens[Role.ANALYST]))


@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("/v1/orders", {"windw": "all"}),  # typo: must not be silently ignored
        ("/v1/orders", {"customer_state": "XX"}),
        ("/v1/orders", {"order_status": "lost"}),
        ("/v1/orders", {"date_from": "2018-02-01", "date_to": "2018-01-01"}),
        ("/v1/orders", {"sort": "customer_city"}),
        ("/v1/orders", {"limit": 501}),
        ("/v1/orders", {"offset": -1}),
        ("/v1/orders", {"window": "everything"}),
        ("/v1/orders/not-a-hex-id", {}),
        ("/v1/deliveries", {"route": "sp>rj"}),
        ("/v1/reviews", {"score": 6}),
        ("/v1/order-items", {"category": "Toys; DROP TABLE"}),
        ("/v1/sales/daily", {"grain": "year"}),
        ("/v1/deliveries/summary", {"group_by": "seller_id"}),
    ],
)
def test_invalid_parameters_are_422(
    client: TestClient, tokens: dict[Role, str], path: str, params: dict[str, str | int]
) -> None:
    response = call(client, tokens, path, **params)
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "validation_error"


def test_paging_reports_the_total_and_is_stable(
    client: TestClient, tokens: dict[Role, str]
) -> None:
    pages = [
        call(client, tokens, "/v1/orders", window="all", limit=3, offset=o).json()
        for o in (0, 3, 6)
    ]
    assert all(p["page"]["total"] == 8 for p in pages)
    seen = [row["order_id"] for p in pages for row in p["data"]]
    assert sorted(seen) == sorted(fx.ORDER_IDS.values())


def test_sorting_and_nulls_last(client: TestClient, tokens: dict[Role, str]) -> None:
    rows = call(client, tokens, "/v1/orders", sort="gmv_brl").json()["data"]
    values = [float(r["gmv_brl"]) for r in rows]
    assert values == sorted(values)
    rows = call(client, tokens, "/v1/deliveries", maturity="all", sort="-delivery_days").json()
    days = [r["delivery_days"] for r in rows["data"]]
    assert days[0] == 400 and days[-1] is None


def test_filters(client: TestClient, tokens: dict[Role, str]) -> None:
    rj = call(client, tokens, "/v1/orders", customer_state="RJ").json()["data"]
    assert [r["order_id"] for r in rj] == [fx.ORDER_IDS["o3"]]
    late = call(client, tokens, "/v1/deliveries", is_late=True).json()["data"]
    assert [r["order_id"] for r in late] == [fx.ORDER_IDS["o3"]]
    toys = call(client, tokens, "/v1/order-items", category="toys", seller_state="RJ").json()
    assert [(r["order_id"], r["order_item_id"]) for r in toys["data"]] == [
        (fx.ORDER_IDS["o8"], 2),
        (fx.ORDER_IDS["o7"], 1),
    ]
    commented = call(client, tokens, "/v1/reviews", maturity="all", has_comment=True).json()
    assert {r["order_id"] for r in commented["data"]} == {fx.ORDER_IDS["o3"], fx.ORDER_IDS["o4"]}
    sellers = call(client, tokens, "/v1/sellers", min_mature_delivered_orders=2).json()["data"]
    assert [s["seller_id"] for s in sellers] == [fx.SP_SELLER]
    # The review score comes with its n (mature orders with a review score).
    assert (sellers[0]["mature_reviews"], sellers[0]["avg_review_score"]) == (2, 4.5)


def test_order_detail_includes_items(client: TestClient, tokens: dict[Role, str]) -> None:
    body = call(client, tokens, f"/v1/orders/{fx.ORDER_IDS['o8']}").json()
    assert body["item_count"] == 2 and len(body["items"]) == 2
    assert body["is_outcome_mature"] is True


@pytest.mark.parametrize("path", ["/v1/orders/{}", "/v1/customers/{}", "/v1/sellers/{}"])
def test_unknown_ids_are_404(client: TestClient, tokens: dict[Role, str], path: str) -> None:
    response = call(client, tokens, path.format("f" * 32))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_meta_matches_the_fixture(client: TestClient, tokens: dict[Role, str]) -> None:
    meta = call(client, tokens, "/v1/meta/as-of").json()
    assert meta["orders_total"] == 8 and meta["orders_core"] == 6
    assert meta["core_orders_mature"] == 4 and meta["core_orders_not_mature"] == 2


def test_missing_marts_give_503_marts_unavailable(
    pg_server: PgServer, fresh_database: Callable[[str], str]
) -> None:
    """A database with the app schema but no marts built yet."""
    name = fresh_database("api_nomarts_test")
    setup = setup_settings_for(pg_server, name)
    apply_roles(setup)
    run_migrations(setup)
    seed_users(setup)
    db = ApiTestDb(server=pg_server, name=name, setup=setup)
    client = new_client(db)
    token = client.post(
        "/v1/auth/login",
        data={"username": "analyst@coreops.example", "password": "test-analyst-password"},
    ).json()["access_token"]
    response = client.get("/v1/meta/as-of", headers=bearer(token))
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "marts_unavailable"
