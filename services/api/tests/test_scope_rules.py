"""The window and maturity rules, end to end on the hand-built fixture (see mart_fixture.py)."""

from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient

from coreops_api.auth.roles import Role

from . import mart_fixture as fx
from .conftest import bearer

ANALYST = Role.ANALYST


Body = dict[str, Any]


def get(client: TestClient, tokens: dict[Role, str], path: str, **params: str | int) -> Body:
    response = client.get(path, params=params, headers=bearer(tokens[ANALYST]))
    assert response.status_code == 200, response.text
    body: Body = response.json()
    return body


def ids(body: Body) -> set[str]:
    return {row["order_id"] for row in body["data"]}


def names(*order_names: str) -> set[str]:
    return {fx.ORDER_IDS[n] for n in order_names}


def test_scope_comes_from_meta_as_of(client: TestClient, tokens: dict[Role, str]) -> None:
    scope = get(client, tokens, "/v1/orders")["scope"]
    assert scope["as_of_date"] == "2018-08-19"
    assert scope["outcome_maturity_days"] == 49
    assert scope["outcome_mature_through"] == "2018-07-01"
    assert scope["window"] == "core"


def test_orders_default_to_the_core_window(client: TestClient, tokens: dict[Role, str]) -> None:
    assert ids(get(client, tokens, "/v1/orders")) == names("o2", "o3", "o4", "o5", "o7", "o8")
    every = get(client, tokens, "/v1/orders", window="all")
    assert ids(every) == set(fx.ORDER_IDS.values())
    assert ids(get(client, tokens, "/v1/orders", window="launch_2016")) == names("o1")
    assert ids(get(client, tokens, "/v1/orders", window="censored_tail_2018")) == names("o6")


def test_every_record_carries_its_flags(client: TestClient, tokens: dict[Role, str]) -> None:
    for row in get(client, tokens, "/v1/orders", window="all")["data"]:
        assert {"window_period", "is_core_window", "is_outcome_mature"} <= set(row)


def test_deliveries_default_to_mature_core(client: TestClient, tokens: dict[Role, str]) -> None:
    body = get(client, tokens, "/v1/deliveries")
    assert ids(body) == names("o2", "o3", "o8")
    assert body["scope"]["maturity"] == "mature"
    recent = get(client, tokens, "/v1/deliveries", maturity="not_mature")
    assert ids(recent) == names("o4", "o5")
    assert all(not row["is_outcome_mature"] for row in recent["data"])


def test_reviews_default_to_mature_core(client: TestClient, tokens: dict[Role, str]) -> None:
    assert ids(get(client, tokens, "/v1/reviews")) == names("o2", "o3", "o8")
    assert ids(get(client, tokens, "/v1/reviews", maturity="all")) == names("o2", "o3", "o4", "o8")


def test_delivery_summary_ignores_immature_extremes(
    client: TestClient, tokens: dict[Role, str]
) -> None:
    body = get(client, tokens, "/v1/deliveries/summary")
    [overall] = body["data"]
    assert overall["orders"] == 3 and overall["delivered_orders"] == 3
    assert overall["late_orders"] == 1
    assert abs(overall["late_rate"] - 1 / 3) < 1e-9
    assert overall["avg_delivery_days"] == 15.0  # o4's 400 days would make it 111.25
    assert body["scope"]["maturity"] == "mature"
    assert body["scope"]["effective_date_from"] == "2017-01-01"
    assert body["scope"]["effective_date_to"] == "2018-07-01"


def test_maturity_cannot_be_switched_off_on_summaries(
    client: TestClient, tokens: dict[Role, str]
) -> None:
    for path in ("/v1/deliveries/summary", "/v1/reviews/summary"):
        response = client.get(path, params={"maturity": "all"}, headers=bearer(tokens[ANALYST]))
        assert response.status_code == 422
        response = client.get(path, params={"window": "all"}, headers=bearer(tokens[ANALYST]))
        assert response.status_code == 422


def test_review_summary_ignores_immature_extremes(
    client: TestClient, tokens: dict[Role, str]
) -> None:
    [overall] = get(client, tokens, "/v1/reviews/summary")["data"]
    assert overall["reviews"] == 3
    assert abs(overall["avg_score"] - 10 / 3) < 1e-9
    assert overall["score_counts"] == {"1": 1, "2": 0, "3": 0, "4": 1, "5": 1}
    assert abs(overall["share_score_1_2"] - 1 / 3) < 1e-9


def test_a_range_past_the_cut_is_clipped_and_says_so(
    client: TestClient, tokens: dict[Role, str]
) -> None:
    body = get(
        client, tokens, "/v1/deliveries/summary", date_from="2018-06-01", date_to="2018-08-19"
    )
    assert body["scope"]["effective_date_from"] == "2018-06-01"
    assert body["scope"]["effective_date_to"] == "2018-07-01"
    [overall] = body["data"]
    assert overall["orders"] == 1 and overall["avg_delivery_days"] == 20.0  # o3 only


def test_an_all_immature_range_gives_null_not_zero(
    client: TestClient, tokens: dict[Role, str]
) -> None:
    for path in ("/v1/deliveries/summary", "/v1/reviews/summary"):
        body = get(client, tokens, path, date_from="2018-07-02")
        [overall] = body["data"]
        n = overall.get("orders", overall.get("reviews"))
        assert n == 0
        metric = overall.get("late_rate", overall.get("avg_score"))
        assert metric is None


def test_summary_groups(client: TestClient, tokens: dict[Role, str]) -> None:
    by_state = get(client, tokens, "/v1/deliveries/summary", group_by="customer_state")["data"]
    assert {g["group"]: g["orders"] for g in by_state} == {"RJ": 1, "SP": 2}
    by_month = get(client, tokens, "/v1/reviews/summary", group_by="month")["data"]
    assert [g["group"] for g in by_month] == ["2017-03-01", "2017-06-01", "2018-07-01"]


def test_sales_default_to_core_and_sum_to_the_core_gmv(
    client: TestClient, tokens: dict[Role, str]
) -> None:
    core = get(client, tokens, "/v1/sales/daily")
    expected = sum(
        (fx.order_gmv(o) for o in fx.ORDERS.values() if o["window"] == "core"), Decimal(0)
    )
    assert sum(Decimal(p["gmv_brl"]) for p in core["data"]) == expected == Decimal("470.00")
    assert core["scope"]["window"] == "core"
    every = get(client, tokens, "/v1/sales/daily", window="all")
    assert sum(Decimal(p["gmv_brl"]) for p in every["data"]) == Decimal("610.00")
    assert every["scope"]["window"] == "all"


def test_monthly_aov_is_recomputed_not_averaged(
    client: TestClient, tokens: dict[Role, str]
) -> None:
    months = get(client, tokens, "/v1/sales/daily", grain="month", date_from="2018-07-01",
                 date_to="2018-07-31")["data"]  # fmt: skip
    [july] = months
    assert july["period_start"] == "2018-07-01"
    assert july["gmv_orders"] == 2 and Decimal(july["gmv_brl"]) == Decimal("120.00")
    assert Decimal(july["aov_brl"]) == Decimal("60.00")


def test_money_is_an_exact_string(client: TestClient, tokens: dict[Role, str]) -> None:
    row = get(client, tokens, f"/v1/orders/{fx.ORDER_IDS['o8']}")
    assert row["gmv_brl"] == "120.00"
    assert [i["price_brl"] for i in row["items"]] == ["80.00", "40.00"]


def test_category_state_sales_have_no_order_count(
    client: TestClient, tokens: dict[Role, str]
) -> None:
    data = get(client, tokens, "/v1/sales/by-category-state")["data"]
    assert {r["category_en"]: Decimal(r["gmv_brl"]) for r in data} == {
        "toys": Decimal("340.00"),
        "bed_bath_table": Decimal("130.00"),
    }
    assert all("orders" not in r for r in data)
