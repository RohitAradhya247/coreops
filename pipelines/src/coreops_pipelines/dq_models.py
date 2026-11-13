"""Model-level sections of the DQ report: rules in force, row counts, reconciliations, dbt.

Every number comes from a query on the built schemas or from dbt's own artifacts
(target/run_results.json and target/manifest.json), so rerunning `make dbt-build`
then `make dq-report` reproduces the sections. If the marts are not built yet, the
sections say so instead of failing.
"""

import json
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

import psycopg
from psycopg import sql

from coreops_pipelines.dbt_run import DBT_PROJECT_DIR

Conn = psycopg.Connection[tuple[object, ...]]

MODEL_SCHEMAS = ("staging", "intermediate", "marts")
TARGET_DIR = DBT_PROJECT_DIR / "target"

# (check, SQL returning (expected, actual)). A check passes when the two are equal.
RECONCILIATIONS: tuple[tuple[str, str], ...] = (
    (
        "Orders: raw = fct_orders",
        "SELECT (SELECT count(*) FROM raw.olist_orders), (SELECT count(*) FROM marts.fct_orders)",
    ),
    (
        "Items: raw (loaded) = fct_order_items",
        "SELECT (SELECT count(*) FROM raw.olist_order_items), "
        "(SELECT count(*) FROM marts.fct_order_items)",
    ),
    (
        "Orders: launch + core + tail = total (meta_as_of)",
        "SELECT orders_total, orders_launch_2016 + orders_core + orders_censored_tail_2018 "
        "FROM marts.meta_as_of",
    ),
    (
        "Core orders: mature + not mature = core (meta_as_of)",
        "SELECT orders_core, core_orders_mature + core_orders_not_mature FROM marts.meta_as_of",
    ),
    (
        "GMV BRL, all periods: items = fct_daily_sales",
        "SELECT (SELECT sum(price_brl) FROM marts.fct_order_items WHERE is_gmv_eligible), "
        "(SELECT sum(gmv_brl) FROM marts.fct_daily_sales)",
    ),
    (
        "GMV BRL, core: items = fct_daily_sales",
        "SELECT (SELECT sum(price_brl) FROM marts.fct_order_items "
        "WHERE is_gmv_eligible AND is_core_window), "
        "(SELECT sum(gmv_brl) FROM marts.fct_daily_sales WHERE is_core_window)",
    ),
    (
        "GMV BRL, core: fct_daily_sales = by category and state",
        "SELECT (SELECT sum(gmv_brl) FROM marts.fct_daily_sales WHERE is_core_window), "
        "(SELECT sum(gmv_brl) FROM marts.fct_daily_sales_by_category_state WHERE is_core_window)",
    ),
    (
        "Core orders: fct_daily_sales = fct_orders",
        "SELECT (SELECT sum(orders) FROM marts.fct_daily_sales WHERE is_core_window), "
        "(SELECT count(*) FROM marts.fct_orders WHERE is_core_window)",
    ),
)

# Delivery and review metrics on all core orders vs mature core orders only.
MATURITY_EFFECT_SQL = """
SELECT label,
       count(*) FILTER (WHERE delivered_to_customer_at IS NOT NULL) AS delivered_orders,
       round(avg(is_late::int), 4) AS late_rate,
       round(avg(delivery_days), 2) AS avg_delivery_days,
       round(avg(review_score), 3) AS avg_review_score
FROM (
    SELECT 'All core orders' AS label, 1 AS ord, * FROM marts.fct_orders WHERE is_core_window
    UNION ALL
    SELECT 'Mature core orders (rule in force)', 2, * FROM marts.fct_orders
    WHERE is_outcome_mature
) x
GROUP BY label, ord ORDER BY ord
"""

# p99 over the reference period N is based on (stored in meta_as_of), plus N itself.
P99_SQL = """
SELECT count(*),
       round(percentile_cont(0.99) WITHIN GROUP (ORDER BY f.delivery_days)::numeric, 1),
       min(m.outcome_maturity_days),
       min(m.maturity_reference_start),
       min(m.maturity_reference_end_exclusive)
FROM marts.fct_orders f
CROSS JOIN marts.meta_as_of m
WHERE f.is_core_window AND f.order_status = 'delivered' AND f.delivery_days IS NOT NULL
  AND f.purchase_date >= m.maturity_reference_start
  AND f.purchase_date < m.maturity_reference_end_exclusive
"""

HEADLINE_SQL = """
SELECT sum(orders), sum(gmv_orders), sum(gmv_brl), round(sum(gmv_brl) / sum(gmv_orders), 2),
       sum(freight_brl)
FROM marts.fct_daily_sales WHERE is_core_window
"""


def marts_built(conn: Conn) -> bool:
    row = conn.execute("SELECT to_regclass('marts.meta_as_of') IS NOT NULL").fetchone()
    return bool(row and row[0])


def model_row_counts(conn: Conn) -> list[tuple[object, ...]]:
    relations = conn.execute(
        "SELECT table_schema, table_name, table_type FROM information_schema.tables "
        "WHERE table_schema = ANY(%s) ORDER BY array_position(%s, table_schema::text), table_name",
        (list(MODEL_SCHEMAS), list(MODEL_SCHEMAS)),
    ).fetchall()
    rows: list[tuple[object, ...]] = []
    for schema, name, kind in relations:
        query = sql.SQL("SELECT count(*) FROM {}.{}").format(
            sql.Identifier(str(schema)), sql.Identifier(str(name))
        )
        count = conn.execute(query).fetchone()
        rows.append((schema, name, "view" if kind == "VIEW" else "table", count[0] if count else 0))
    return rows


def reconciliation_rows(conn: Conn) -> list[tuple[object, ...]]:
    rows: list[tuple[object, ...]] = []
    for label, statement in RECONCILIATIONS:
        result = conn.execute(statement).fetchone()
        expected, actual = result if result else (None, None)
        rows.append((label, expected, actual, "PASS" if expected == actual else "**FAIL**"))
    return rows


def dbt_summary(target_dir: Path = TARGET_DIR) -> tuple[list[tuple[object, ...]], str]:
    """Counts by node type and status from the last dbt run, plus a one-line description."""
    results_path = target_dir / "run_results.json"
    if not results_path.exists():
        return [], "No `target/run_results.json` yet: run `make dbt-build`."
    payload = json.loads(results_path.read_text())
    counts: Counter[tuple[str, str]] = Counter(
        (r["unique_id"].split(".")[0], r["status"]) for r in payload["results"]
    )
    rows: list[tuple[object, ...]] = [
        (kind, status, n) for (kind, status), n in sorted(counts.items())
    ]
    meta, args = payload["metadata"], payload.get("args", {})
    selected = args.get("select") or []
    scope = "every node" if not selected else f"selection {selected}"
    description = (
        f"From the last `dbt {args.get('which', '?')}` ({scope}), dbt {meta['dbt_version']}, "
        f"generated {meta['generated_at'][:19].replace('T', ' ')} UTC, "
        f"{payload['elapsed_time']:.1f} s."
    )
    return rows, description


def thresholded_tests(target_dir: Path = TARGET_DIR) -> list[tuple[object, ...]]:
    """Tests whose config tolerates failures (severity warn, or error_if other than != 0)."""
    manifest_path = target_dir / "manifest.json"
    if not manifest_path.exists():
        return []
    nodes = json.loads(manifest_path.read_text())["nodes"].values()
    rows: list[tuple[object, ...]] = []
    for node in nodes:
        if node["resource_type"] != "test":
            continue
        config = node["config"]
        if config.get("severity", "ERROR").upper() != "ERROR" or config.get("error_if") != "!= 0":
            rows.append((node["name"], config.get("severity"), config.get("error_if")))
    return rows


def headline_rows(conn: Conn) -> Sequence[tuple[object, ...]]:
    result = conn.execute(HEADLINE_SQL).fetchone()
    if not result:
        return []
    orders, gmv_orders, gmv, aov, freight = result
    return [
        ("Core orders (all statuses)", orders),
        ("Core GMV-eligible orders with items", gmv_orders),
        ("Core GMV (BRL)", gmv),
        ("Core AOV (BRL)", aov),
        ("Core freight on GMV-eligible orders (BRL, not in GMV)", freight),
    ]
