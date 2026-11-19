"""Prove the chat views give the same numbers as the API (docs/plans/phase-4.md, section 3).

Usage:
    uv run python -m coreops_pipelines.chat_parity      (or: make chat-parity; also run by
                                                         make trace-check)

Each check runs a canonical query on the chat views AS THE CHAT LOGIN of its scope (so it also
proves the scope can compute the figure), calls the matching API endpoint as the demo analyst,
and compares: counts exactly, money to the cent, rates and averages to 1e-9 (relative). The
views apply the window and maturity rules in the database; the API applies them in code; equal
numbers mean the two agree. Exits non-zero on any difference.
"""

import sys
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

import psycopg
import structlog
from psycopg.rows import dict_row

from coreops_core.logging import configure_logging
from coreops_pipelines.config import PipelineSettings
from coreops_pipelines.trace_check import ApiClient, TraceSettings

log = structlog.get_logger(__name__)

DELIVERY_DAILY = """
SELECT {group} sum(orders) AS orders, sum(delivered_orders) AS delivered_orders,
       sum(late_orders) AS late_orders,
       sum(late_orders)::numeric / nullif(sum(late_known), 0) AS late_rate,
       sum(delivery_days_sum) / nullif(sum(delivery_days_n), 0) AS avg_delivery_days,
       sum(days_vs_estimate_sum)::numeric / nullif(sum(days_vs_estimate_n), 0)
         AS avg_days_vs_estimate
FROM delivery_daily {group_by}"""
DELIVERY_ROWS = """
SELECT {group} count(*) AS orders, count(delivered_to_customer_at) AS delivered_orders,
       count(*) FILTER (WHERE is_late) AS late_orders, avg(is_late::int) AS late_rate,
       avg(delivery_days) AS avg_delivery_days,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY delivery_days) AS p50_delivery_days,
       percentile_cont(0.9) WITHIN GROUP (ORDER BY delivery_days) AS p90_delivery_days,
       avg(days_vs_estimate) AS avg_days_vs_estimate
FROM delivery_outcomes {group_by}"""
# A score count over the aggregate view is a SUM of per-day counts, and SUM over no rows is NULL,
# so it needs coalesce to give 0 like the API (and like count(*) on the row view).
REVIEW_DAILY = """
SELECT {group} sum(reviews) AS reviews,
       sum(review_score * reviews)::numeric / nullif(sum(reviews), 0) AS avg_score,
       coalesce(sum(reviews) FILTER (WHERE review_score = 1), 0) AS score_1,
       coalesce(sum(reviews) FILTER (WHERE review_score = 5), 0) AS score_5,
       sum(answer_lag_days_sum) / nullif(sum(answer_lag_n), 0) AS avg_answer_lag_days
FROM review_daily {group_by}"""
REVIEW_ROWS = """
SELECT {group} count(*) AS reviews, avg(review_score) AS avg_score,
       count(*) FILTER (WHERE review_score = 1) AS score_1,
       count(*) FILTER (WHERE review_score = 5) AS score_5,
       avg(answer_lag_days) AS avg_answer_lag_days
FROM review_outcomes {group_by}"""


def grouped(sql: str, column: str | None) -> str:
    if column is None:
        return sql.format(group="", group_by="")
    return sql.format(group=f"{column} AS grp,", group_by="GROUP BY 1 ORDER BY 1")


@dataclass(frozen=True)
class Check:
    name: str
    scope: str
    sql: str
    endpoint: str
    params: dict[str, str]
    fields: tuple[str, ...]


MONTH = "date_trunc('month', purchase_date)::date"
DELIVERY_FIELDS = ("orders", "delivered_orders", "late_orders", "late_rate",
                   "avg_delivery_days", "avg_days_vs_estimate")  # fmt: skip
REVIEW_FIELDS = ("reviews", "avg_score", "score_1", "score_5", "avg_answer_lag_days")
CHECKS: tuple[Check, ...] = (
    Check("delivery overall, exec aggregates", "exec", grouped(DELIVERY_DAILY, None),
          "/v1/deliveries/summary", {}, DELIVERY_FIELDS),
    Check("delivery by customer state, exec aggregates", "exec",
          grouped(DELIVERY_DAILY, "customer_state"), "/v1/deliveries/summary",
          {"group_by": "customer_state"}, DELIVERY_FIELDS),
    Check("delivery overall with percentiles, analyst rows", "analyst",
          grouped(DELIVERY_ROWS, None), "/v1/deliveries/summary", {},
          (*DELIVERY_FIELDS, "p50_delivery_days", "p90_delivery_days")),
    Check("delivery by seller state, support rows", "support",
          grouped(DELIVERY_ROWS, "seller_state"), "/v1/deliveries/summary",
          {"group_by": "seller_state"}, DELIVERY_FIELDS),
    Check("delivery by month, analyst rows", "analyst", grouped(DELIVERY_ROWS, MONTH),
          "/v1/deliveries/summary", {"group_by": "month"}, DELIVERY_FIELDS),
    Check("reviews overall, exec aggregates", "exec", grouped(REVIEW_DAILY, None),
          "/v1/reviews/summary", {}, REVIEW_FIELDS),
    Check("reviews by customer state, exec aggregates", "exec",
          grouped(REVIEW_DAILY, "customer_state"), "/v1/reviews/summary",
          {"group_by": "customer_state"}, REVIEW_FIELDS),
    Check("reviews by customer state, support rows", "support",
          grouped(REVIEW_ROWS, "customer_state"), "/v1/reviews/summary",
          {"group_by": "customer_state"}, REVIEW_FIELDS),
    Check("reviews by month, analyst rows", "analyst", grouped(REVIEW_ROWS, MONTH),
          "/v1/reviews/summary", {"group_by": "month"}, REVIEW_FIELDS),
)  # fmt: skip
SALES_SQL = (
    "SELECT sum(orders) AS orders, sum(gmv_orders) AS gmv_orders, sum(items) AS items, "
    "sum(gmv_brl) AS gmv_brl, sum(freight_brl) AS freight_brl FROM daily_sales"
)


def same(a: Any, b: Any) -> bool:
    if a is None or b is None:
        return a is None and b is None
    x, y = Decimal(str(a)), Decimal(str(b))
    if x == y:
        return True
    if _places(x) <= 2 and _places(y) <= 2:  # counts and money: exact, to the cent
        return False
    return abs(x - y) <= Decimal("1e-9") * max(abs(x), abs(y))


def _places(value: Decimal) -> int:
    exponent = value.normalize().as_tuple().exponent
    return -exponent if isinstance(exponent, int) and exponent < 0 else 0


def api_value(row: dict[str, Any], field: str) -> Any:
    if field.startswith("score_"):
        return row["score_counts"][field.removeprefix("score_")]
    return row[field]


def compare(
    check: Check, sql_rows: list[dict[str, Any]], api_rows: list[dict[str, Any]]
) -> tuple[int, list[str]]:
    api_by_group = {r.get("group"): r for r in api_rows}
    differences: list[str] = []
    compared = 0
    for row in sql_rows:
        raw = row.get("grp")
        key = raw.isoformat() if isinstance(raw, date) else raw
        api_row = api_by_group.get(key)
        if api_row is None:
            differences.append(f"group {key!r} missing from the API")
            continue
        for field in check.fields:
            compared += 1
            if not same(row[field], api_value(api_row, field)):
                differences.append(
                    f"{key} {field}: chat {row[field]} != api {api_value(api_row, field)}"
                )
    if len(sql_rows) != len(api_rows):
        differences.append(f"{len(sql_rows)} groups in chat views, {len(api_rows)} in the API")
    return compared, differences


def run_check(settings: PipelineSettings, api: ApiClient, check: Check) -> tuple[int, list[str]]:
    with psycopg.connect(settings.chat_conninfo(check.scope), row_factory=dict_row) as conn:
        sql_rows = conn.execute(check.sql.encode()).fetchall()
    return compare(check, sql_rows, api.get(check.endpoint, check.params)["data"])


def sales_check(settings: PipelineSettings, api: ApiClient) -> tuple[int, list[str]]:
    """Headline sales and AOV, exec login vs the sum of the API's monthly series."""
    with psycopg.connect(settings.chat_conninfo("exec"), row_factory=dict_row) as conn:
        chat = conn.execute(SALES_SQL.encode()).fetchone()
    assert chat is not None
    months = api.get("/v1/sales/daily", {"grain": "month"})["data"]
    totals = {f: sum(Decimal(str(m[f])) for m in months) for f in chat}
    differences = [
        f"{f}: chat {chat[f]} != api {totals[f]}" for f in chat if not same(chat[f], totals[f])
    ]
    aov_chat = chat["gmv_brl"] / chat["gmv_orders"]
    aov_api = totals["gmv_brl"] / totals["gmv_orders"]
    if not same(aov_chat, aov_api):
        differences.append(f"aov: chat {aov_chat} != api {aov_api}")
    return len(chat) + 1, differences


def main() -> int:
    configure_logging()
    settings, trace = PipelineSettings(), TraceSettings()
    api = ApiClient(trace.trace_api_url)
    api.login("analyst@coreops.example", trace.demo_analyst_password.get_secret_value())
    results = [("sales headline and AOV, exec aggregates", *sales_check(settings, api))]
    results += [(c.name, *run_check(settings, api, c)) for c in CHECKS]
    for name, compared, differences in results:
        if differences:
            log.error("chat_parity_differs", check=name, differences=differences[:10])
        else:
            log.info("chat_parity_matches", check=name, values_compared=compared)
    failed = [name for name, _, d in results if d]
    log.info("chat_parity_done", checks=len(results), values=sum(r[1] for r in results),
             failed=failed)  # fmt: skip
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
