"""A small, hand-built set of mart rows for the API tests (synthetic, not Olist data).

Built around the edge cases the API must get right (as-of 2018-08-19, N = 49, so outcomes count
purchases through 2018-07-01):

order  purchased    window              mature  status     notes
o1     2016-10-10   launch_2016         no      delivered  outside core: excluded by default
o2     2017-03-01   core                yes     delivered  10 days, on time, score 5
o3     2018-07-01   core                yes     delivered  20 days, LATE, score 1 (last mature day)
o4     2018-07-02   core                no      delivered  400 days, LATE, score 1 (first immature
                                                           day; extreme on purpose)
o5     2018-08-19   core                no      shipped    the as-of date itself; not delivered
o6     2018-09-03   censored_tail_2018  no      created    after the as-of date
o7     2017-05-05   core                yes     canceled   not GMV-eligible
o8     2017-06-10   core                yes     delivered  15 days, on time, score 4, two
                                                           categories, two sellers

Mature delivery summary must be: 3 orders (o2, o3, o8), late rate 1/3, avg 15.0 days.
Mature review summary must be: 3 reviews (5, 1, 4), avg 3.33. o4's 400 days and score 1 must
never move either number.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import Connection, insert

from coreops_api.marts import tables as m

AS_OF = date(2018, 8, 19)
MATURE_THROUGH = date(2018, 7, 1)


def hexid(prefix: str, n: int) -> str:
    """Deterministic 32-hex ids: 'o'rders a, 'c'ustomers c, 's'ellers 5, 'p'roducts p->d."""
    code = {"o": "a", "c": "c", "s": "5", "p": "d"}[prefix]
    return f"{code}{n:031x}"


SP_SELLER, RJ_SELLER = hexid("s", 1), hexid("s", 2)
ORDERS: dict[str, dict[str, Any]] = {
    # name: purchase, window, mature, status, customer state, delivery days, late, score, items
    "o1": dict(day=date(2016, 10, 10), window="launch_2016", mature=False, status="delivered",
               state="SP", days=8, late=False, score=3, items=[(SP_SELLER, "toys", "100.00")]),
    "o2": dict(day=date(2017, 3, 1), window="core", mature=True, status="delivered",
               state="SP", days=10, late=False, score=5, items=[(SP_SELLER, "toys", "200.00")]),
    "o3": dict(day=date(2018, 7, 1), window="core", mature=True, status="delivered",
               state="RJ", days=20, late=True, score=1,
               items=[(RJ_SELLER, "bed_bath_table", "50.00")]),
    "o4": dict(day=date(2018, 7, 2), window="core", mature=False, status="delivered",
               state="SP", days=400, late=True, score=1,
               items=[(SP_SELLER, "toys", "70.00")]),
    "o5": dict(day=AS_OF, window="core", mature=False, status="shipped",
               state="SP", days=None, late=None, score=None, items=[(SP_SELLER, "toys", "30.00")]),
    "o6": dict(day=date(2018, 9, 3), window="censored_tail_2018", mature=False, status="created",
               state="MG", days=None, late=None, score=None, carrier=False,
               items=[(SP_SELLER, "toys", "40.00")]),
    "o7": dict(day=date(2017, 5, 5), window="core", mature=True, status="canceled",
               state="MG", days=None, late=None, score=None, carrier=False,
               items=[(RJ_SELLER, "toys", "25.00")]),
    "o8": dict(day=date(2017, 6, 10), window="core", mature=True, status="delivered",
               state="SP", days=15, late=False, score=4,
               items=[(SP_SELLER, "bed_bath_table", "80.00"), (RJ_SELLER, "toys", "40.00")]),
}  # fmt: skip
ORDER_IDS = {name: hexid("o", i + 1) for i, name in enumerate(ORDERS)}
CUSTOMER_IDS = {name: hexid("c", i + 1) for i, name in enumerate(ORDERS)}
PRODUCT_IDS = {"toys": hexid("p", 1), "bed_bath_table": hexid("p", 2)}
SELLER_STATE = {SP_SELLER: "SP", RJ_SELLER: "RJ"}
FREIGHT = Decimal("10.00")


def gmv_eligible(order: dict[str, Any]) -> bool:
    return order["status"] not in ("canceled", "unavailable")


def order_gmv(order: dict[str, Any]) -> Decimal:
    items = sum((Decimal(price) for _, _, price in order["items"]), Decimal(0))
    return items if gmv_eligible(order) else Decimal(0)


def _flags(o: dict[str, Any]) -> dict[str, Any]:
    return {
        "window_period": o["window"],
        "is_core_window": o["window"] == "core",
        "is_outcome_mature": o["mature"],
    }


def _times(o: dict[str, Any]) -> dict[str, Any]:
    purchased = datetime.combine(o["day"], datetime.min.time()) + timedelta(hours=10)
    carrier = purchased + timedelta(days=2) if o.get("carrier", True) else None
    delivered = purchased + timedelta(days=o["days"]) if o["days"] is not None else None
    estimate = o["day"] + timedelta(days=(o["days"] or 30) + (-1 if o["late"] else 5))
    return {
        "purchased_at": purchased,
        "carrier": carrier,
        "delivered": delivered,
        "estimate": estimate,
    }


def order_rows() -> list[dict[str, Any]]:
    rows = []
    for name, o in ORDERS.items():
        t = _times(o)
        items_value = sum((Decimal(p) for _, _, p in o["items"]), Decimal(0))
        rows.append(
            {
                "order_id": ORDER_IDS[name],
                "customer_id": CUSTOMER_IDS[name],
                "customer_unique_id": CUSTOMER_IDS[name],
                "customer_state": o["state"],
                "customer_city": "cidade",
                "order_status": o["status"],
                "purchased_at": t["purchased_at"],
                "purchase_date": o["day"],
                "approved_at": t["purchased_at"],
                "delivered_to_carrier_at": t["carrier"],
                "delivered_to_customer_at": t["delivered"],
                "estimated_delivery_date": t["estimate"],
                "item_count": len(o["items"]),
                "seller_count": len({s for s, _, _ in o["items"]}),
                "items_value_brl": items_value,
                "freight_brl": FREIGHT * len(o["items"]),
                "payments_total_brl": items_value + FREIGHT * len(o["items"]),
                "gmv_brl": order_gmv(o),
                "delivery_days": Decimal(o["days"]) if o["days"] is not None else None,
                "days_vs_estimate": (1 if o["late"] else -5) if o["days"] is not None else None,
                "is_late": o["late"],
                "has_date_anomaly": False,
                "review_score": o["score"],
                "is_gmv_eligible": gmv_eligible(o),
                **_flags(o),
            }
        )
    return rows


def item_rows() -> list[dict[str, Any]]:
    rows = []
    for name, o in ORDERS.items():
        for n, (seller, category, price) in enumerate(o["items"], start=1):
            rows.append(
                {
                    "order_id": ORDER_IDS[name],
                    "order_item_id": n,
                    "product_id": PRODUCT_IDS[category],
                    "seller_id": seller,
                    "category_pt": category,
                    "category_en": category,
                    "seller_state": SELLER_STATE[seller],
                    "customer_state": o["state"],
                    "order_status": o["status"],
                    "purchase_date": o["day"],
                    "price_brl": Decimal(price),
                    "freight_brl": FREIGHT,
                    "gmv_brl": Decimal(price) if gmv_eligible(o) else Decimal(0),
                    "is_gmv_eligible": gmv_eligible(o),
                    **_flags(o),
                }
            )
    return rows


DELIVERY_COPIED_COLUMNS = (
    "seller_count",
    "purchase_date",
    "delivered_to_carrier_at",
    "delivered_to_customer_at",
    "estimated_delivery_date",
    "delivery_days",
    "days_vs_estimate",
    "is_late",
    "has_date_anomaly",
)


def delivery_rows(orders: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for name, o in ORDERS.items():
        row = next(r for r in orders if r["order_id"] == ORDER_IDS[name])
        if row["delivered_to_carrier_at"] is None:
            continue
        seller = o["items"][0][0]
        rows.append(
            {
                "order_id": row["order_id"],
                "first_seller_id": seller,
                "seller_state": SELLER_STATE[seller],
                "customer_state": o["state"],
                "route": f"{SELLER_STATE[seller]}>{o['state']}",
                **{k: row[k] for k in DELIVERY_COPIED_COLUMNS},
                **_flags(o),
            }
        )
    return rows


def review_rows(orders: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for i, (name, o) in enumerate(ORDERS.items(), start=1):
        if o["score"] is None:
            continue
        row = next(r for r in orders if r["order_id"] == ORDER_IDS[name])
        created = row["purchased_at"] + timedelta(days=(o["days"] or 0) + 1)
        rows.append(
            {
                "order_id": row["order_id"],
                "review_id": hexid("o", 100 + i),
                "review_score": o["score"],
                "review_comment_title": None,
                "review_comment_message": "produto chegou quebrado" if o["score"] == 1 else None,
                "review_created_at": created,
                "review_answered_at": created + timedelta(days=2),
                "answer_lag_days": Decimal(2),
                "reviews_on_order": 1,
                "order_status": o["status"],
                "purchase_date": o["day"],
                "is_late": o["late"],
                **_flags(o),
            }
        )
    return rows


def daily_sales_rows(orders: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for row in sorted(orders, key=lambda r: r["purchase_date"]):
        eligible = row["is_gmv_eligible"]
        day = row["purchase_date"]
        rows.append(
            {
                "date_day": day,
                "week_start": day - timedelta(days=day.weekday()),
                "month_start": day.replace(day=1),
                "orders": 1,
                "gmv_orders": 1 if eligible else 0,
                "items": Decimal(row["item_count"]) if eligible else Decimal(0),
                "gmv_brl": row["gmv_brl"],
                "freight_brl": row["freight_brl"] if eligible else Decimal(0),
                "aov_brl": row["gmv_brl"] if eligible else None,
                "window_period": row["window_period"],
                "is_core_window": row["is_core_window"],
            }
        )
    return rows


def category_state_rows(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[Any, ...], dict[str, Any]] = {}
    for item in items:
        if not item["is_gmv_eligible"]:
            continue
        key = (item["purchase_date"], item["category_en"], item["customer_state"])
        row = grouped.setdefault(
            key,
            {
                "date_day": key[0],
                "category_en": key[1],
                "customer_state": key[2],
                "items": 0,
                "gmv_brl": Decimal(0),
                "freight_brl": Decimal(0),
                "window_period": item["window_period"],
                "is_core_window": item["is_core_window"],
            },
        )
        row["items"] += 1
        row["gmv_brl"] += item["gmv_brl"]
        row["freight_brl"] += item["freight_brl"]
    return list(grouped.values())


def meta_row(orders: list[dict[str, Any]]) -> dict[str, Any]:
    by_window = {w: sum(1 for r in orders if r["window_period"] == w) for w in
                 ("launch_2016", "core", "censored_tail_2018")}  # fmt: skip
    mature = sum(1 for r in orders if r["is_outcome_mature"])
    return {
        "as_of_date": AS_OF,
        "core_window_start": date(2017, 1, 1),
        "core_window_end": AS_OF,
        "outcome_maturity_days": 49,
        "maturity_reference_start": date(2017, 1, 1),
        "maturity_reference_end_exclusive": date(2018, 5, 1),
        "maturity_basis": "test fixture",
        "outcome_mature_through": MATURE_THROUGH,
        "orders_total": len(orders),
        "orders_launch_2016": by_window["launch_2016"],
        "orders_core": by_window["core"],
        "orders_censored_tail_2018": by_window["censored_tail_2018"],
        "core_orders_mature": mature,
        "core_orders_not_mature": by_window["core"] - mature,
        "rule_approved_on": date(2026, 11, 13),
        "rule_summary": "test fixture",
    }


def date_row(d: date) -> dict[str, Any]:
    if d < date(2017, 1, 1):
        window = "launch_2016"
    else:
        window = "core" if d <= AS_OF else "censored_tail_2018"
    return {
        "date_day": d,
        "week_start": d - timedelta(days=d.weekday()),
        "month_start": d.replace(day=1),
        "iso_weekday": d.isoweekday(),
        "window_period": window,
        "is_core_window": window == "core",
        "is_after_as_of": d > AS_OF,
    }


def dimension_rows(orders: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    customers = [
        {
            "customer_unique_id": r["customer_unique_id"],
            "customer_state": r["customer_state"],
            "customer_city": "cidade",
            "first_order_date": r["purchase_date"],
            "last_order_date": r["purchase_date"],
            "orders_all_periods": 1,
            "core_orders": 1 if r["is_core_window"] else 0,
            "gmv_brl": r["gmv_brl"] if r["is_core_window"] else Decimal(0),
            "last_core_order_date": r["purchase_date"] if r["is_core_window"] else None,
            "recency_days": (AS_OF - r["purchase_date"]).days if r["is_core_window"] else None,
        }
        for r in orders
    ]
    sellers = [
        {"seller_id": SP_SELLER, "seller_zip_prefix": "01000", "seller_city": "sao paulo",
         "seller_state": "SP", "first_sale_date": date(2016, 10, 10),
         "last_sale_date": date(2018, 9, 3), "core_orders": 4, "core_items": 4,
         "gmv_brl": Decimal("380.00"), "mature_delivered_orders": 2, "late_rate": Decimal("0"),
         "avg_delivery_days": Decimal("12.50"), "mature_reviews": 2,
         "avg_review_score": Decimal("4.50")},
        {"seller_id": RJ_SELLER, "seller_zip_prefix": "20000", "seller_city": "rio de janeiro",
         "seller_state": "RJ", "first_sale_date": date(2017, 5, 5),
         "last_sale_date": date(2018, 7, 1), "core_orders": 2, "core_items": 2,
         "gmv_brl": Decimal("90.00"), "mature_delivered_orders": 1, "late_rate": Decimal("1"),
         "avg_delivery_days": Decimal("20.00"), "mature_reviews": 1,
         "avg_review_score": Decimal("1.00")},
    ]  # fmt: skip
    product_size = {
        "product_name_length": 40,
        "product_description_length": 300,
        "product_photos_qty": 1,
        "product_weight_g": 500,
        "product_length_cm": 20,
        "product_height_cm": 10,
        "product_width_cm": 15,
    }
    products = [
        {"product_id": pid, "category_pt": cat, "category_en": cat,
         "category_source": "translation", **product_size}
        for cat, pid in PRODUCT_IDS.items()
    ]  # fmt: skip
    dates = [date_row(d) for d in sorted({r["purchase_date"] for r in orders})]
    return {"customers": customers, "sellers": sellers, "products": products, "dates": dates}


def load(conn: Connection) -> None:
    """Create the declared mart tables and insert the fixture (run as the test dbt role)."""
    m.metadata.create_all(conn)
    orders, items = order_rows(), item_rows()
    dims = dimension_rows(orders)
    for table, rows in (
        (m.fct_orders, orders),
        (m.fct_order_items, items),
        (m.fct_deliveries, delivery_rows(orders)),
        (m.fct_reviews, review_rows(orders)),
        (m.fct_daily_sales, daily_sales_rows(orders)),
        (m.fct_daily_sales_by_category_state, category_state_rows(items)),
        (m.dim_customers, dims["customers"]),
        (m.dim_sellers, dims["sellers"]),
        (m.dim_products, dims["products"]),
        (m.dim_date, dims["dates"]),
        (m.meta_as_of, [meta_row(orders)]),
    ):
        conn.execute(insert(table), rows)
