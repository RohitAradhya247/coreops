"""Write docs/phase-reports/phase-1-data-quality.md (and its chart) from live queries.

Usage:
    uv run python -m coreops_pipelines.dq_report      (or: make dq-report)

Sections 1-6 query `raw`; sections 6 (rules in force), 7 and 8 query the dbt-built
schemas and dbt's artifacts (see dq_models.py). Run `make dbt-build` first. Every
number comes from a query, so rerunning reproduces the document. Hand-written
commentary (the approved tail rule and its reasoning) lives in
docs/phase-reports/phase-1/dq-notes.md and is pasted in unchanged; this script
never edits it.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # file output only, no display

import matplotlib.pyplot as plt
import psycopg
import structlog
from matplotlib.dates import DateFormatter, MonthLocator
from matplotlib.ticker import MaxNLocator

from coreops_core.logging import configure_logging
from coreops_pipelines import dq_models
from coreops_pipelines.config import PipelineSettings
from coreops_pipelines.manifest import MANIFEST_PATH, read_manifest
from coreops_pipelines.olist import TABLES

log = structlog.get_logger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[3]
REPORT_PATH = REPO_ROOT / "docs" / "phase-reports" / "phase-1-data-quality.md"
ASSET_DIR = REPO_ROOT / "docs" / "phase-reports" / "phase-1"
CHART_PATH = ASSET_DIR / "orders-per-week.png"
NOTES_PATH = ASSET_DIR / "dq-notes.md"

Rows = list[tuple[object, ...]]
Conn = psycopg.Connection[tuple[object, ...]]

# Status groups for the weekly chart. "In progress" = not yet delivered or cancelled.
STATUS_GROUPS = (
    ("delivered", "Delivered", "#2a78d6"),
    ("cancelled", "Canceled or unavailable", "#eb6834"),
    ("open", "Still in progress (shipped, invoiced, ...)", "#1baf7a"),
)

NATURAL_KEYS: tuple[tuple[str, str], ...] = (
    ("olist_orders", "order_id"),
    ("olist_customers", "customer_id"),
    ("olist_customers", "customer_unique_id"),
    ("olist_sellers", "seller_id"),
    ("olist_products", "product_id"),
    ("olist_order_items", "order_id, order_item_id"),
    ("olist_order_payments", "order_id, payment_sequential"),
    ("olist_order_reviews", "review_id"),
    ("olist_order_reviews", "order_id"),
    ("olist_order_reviews", "review_id, order_id"),
    ("product_category_name_translation", "product_category_name"),
    ("olist_geolocation", "geolocation_zip_code_prefix"),
)

# Data issues worth knowing before modelling. Each is (label, SQL returning one count, how the
# models handle it, naming the model or test that does it).
ISSUE_PROBES: tuple[tuple[str, str, str], ...] = (
    (
        "Products with no category",
        "SELECT count(*) FROM raw.olist_products WHERE product_category_name IS NULL",
        "Kept; `category_en = 'unknown'` (`int_products__categorised`).",
    ),
    (
        "Product categories with no English translation",
        "SELECT count(DISTINCT p.product_category_name) FROM raw.olist_products p "
        "LEFT JOIN raw.product_category_name_translation t USING (product_category_name) "
        "WHERE p.product_category_name IS NOT NULL AND t.product_category_name IS NULL",
        "English names from the seed `category_translation_overrides` "
        "(`int_products__categorised`); a test fails if a new untranslated category appears.",
    ),
    (
        "Orders `delivered` with no customer delivery date",
        "SELECT count(*) FROM raw.olist_orders WHERE order_status = 'delivered' "
        "AND order_delivered_customer_date IS NULL",
        "Kept; `delivery_days` and `is_late` are NULL, so they drop out of delivery metrics "
        "(`int_orders__delivery`).",
    ),
    (
        "Orders `delivered` with no approval time",
        "SELECT count(*) FROM raw.olist_orders WHERE order_status = 'delivered' "
        "AND order_approved_at IS NULL",
        "Kept; `days_to_approve` is NULL.",
    ),
    (
        "Orders delivered to the customer before the carrier picked them up",
        "SELECT count(*) FROM raw.olist_orders "
        "WHERE order_delivered_customer_date < order_delivered_carrier_date",
        "Kept and flagged: `has_date_anomaly` (`int_orders__delivery`).",
    ),
    (
        "Orders handed to the carrier before purchase",
        "SELECT count(*) FROM raw.olist_orders "
        "WHERE order_delivered_carrier_date < order_purchase_timestamp",
        "Kept and flagged: `has_date_anomaly`.",
    ),
    (
        "Orders with no items",
        "SELECT count(*) FROM raw.olist_orders o WHERE NOT EXISTS "
        "(SELECT 1 FROM raw.olist_order_items i WHERE i.order_id = o.order_id)",
        "Kept in `fct_orders` with `item_count = 0`, `gmv_brl = 0`; not counted in `gmv_orders` "
        "or AOV.",
    ),
    (
        "Orders with no payment",
        "SELECT count(*) FROM raw.olist_orders o WHERE NOT EXISTS "
        "(SELECT 1 FROM raw.olist_order_payments p WHERE p.order_id = o.order_id)",
        "Kept; `payments_total_brl = 0`. Payments are not used for GMV.",
    ),
    (
        "Orders with more than one review",
        "SELECT count(*) FROM (SELECT order_id FROM raw.olist_order_reviews "
        "GROUP BY order_id HAVING count(*) > 1) x",
        "One review per order: the latest answered (`int_reviews__one_per_order`); "
        "`reviews_on_order` keeps the count.",
    ),
    (
        "Review ids used on more than one order",
        "SELECT count(*) FROM (SELECT review_id FROM raw.olist_order_reviews "
        "GROUP BY review_id HAVING count(DISTINCT order_id) > 1) x",
        "Staging key is (`review_id`, `order_id`); `fct_reviews` is keyed by `order_id`.",
    ),
    (
        "Payments of type `not_defined`",
        "SELECT count(*) FROM raw.olist_order_payments WHERE payment_type = 'not_defined'",
        "Kept as an accepted value; payments are not used for GMV.",
    ),
    (
        "Items with price <= 0",
        "SELECT count(*) FROM raw.olist_order_items WHERE price <= 0",
        "None found; `price_brl > 0` is a hard-error staging test.",
    ),
    (
        "Geolocation points outside Brazil's bounding box (lat -34..6, lng -74..-34)",
        "SELECT count(*) FROM raw.olist_geolocation WHERE geolocation_lat NOT BETWEEN -34 AND 6 "
        "OR geolocation_lng NOT BETWEEN -74 AND -34",
        "Flagged `is_in_brazil_bbox` in staging; dropped from `int_geolocation__by_zip`.",
    ),
    (
        "Customer zip prefixes not found in geolocation",
        "SELECT count(DISTINCT c.customer_zip_code_prefix) FROM raw.olist_customers c "
        "WHERE NOT EXISTS (SELECT 1 FROM raw.olist_geolocation g "
        "WHERE g.geolocation_zip_code_prefix = c.customer_zip_code_prefix)",
        "No point in `int_geolocation__by_zip`. No Phase 1 mart joins geolocation; Phase 3 maps "
        "by state.",
    ),
)

ISSUE_PROBES += (
    (
        "Canceled or unavailable orders that have items",
        "SELECT count(DISTINCT o.order_id) FROM raw.olist_orders o "
        "JOIN raw.olist_order_items i USING (order_id) "
        "WHERE o.order_status IN ('canceled', 'unavailable')",
        "Excluded from GMV (`is_gmv_eligible = false`, `gmv_brl = 0`); still counted as orders.",
    ),
    (
        "Orders whose payments differ from items + freight by more than 1 BRL",
        "SELECT count(*) FROM (SELECT order_id, sum(price + freight_value) AS v "
        "FROM raw.olist_order_items GROUP BY order_id) i "
        "JOIN (SELECT order_id, sum(payment_value) AS pv FROM raw.olist_order_payments "
        "GROUP BY order_id) p USING (order_id) WHERE abs(pv - v) > 1",
        "Expected (installment interest, vouchers). GMV uses item prices, never payments.",
    ),
)

# Every week from the first to the last purchase, including weeks with no orders (shown as 0).
WEEKLY_SQL = """
WITH weeks AS (
    SELECT generate_series(
        date_trunc('week', min(order_purchase_timestamp)),
        date_trunc('week', max(order_purchase_timestamp)),
        interval '1 week'
    )::date AS week
    FROM raw.olist_orders
)
SELECT w.week,
       count(o.order_id) AS orders,
       count(o.order_id) FILTER (WHERE o.order_status = 'delivered') AS delivered,
       count(o.order_id) FILTER (WHERE o.order_status IN ('canceled', 'unavailable'))
           AS cancelled,
       count(o.order_id) FILTER (
           WHERE o.order_status NOT IN ('delivered', 'canceled', 'unavailable')
       ) AS open
FROM weeks w
LEFT JOIN raw.olist_orders o
       ON date_trunc('week', o.order_purchase_timestamp)::date = w.week
GROUP BY w.week ORDER BY w.week
"""

MONTHLY_SQL = """
SELECT to_char(date_trunc('month', order_purchase_timestamp), 'YYYY-MM') AS month,
       count(*) AS orders,
       count(*) FILTER (WHERE order_status = 'delivered') AS delivered,
       count(*) FILTER (WHERE order_status IN ('canceled', 'unavailable')) AS cancelled,
       count(DISTINCT order_purchase_timestamp::date) AS days_with_orders,
       min(order_purchase_timestamp)::date AS first_day,
       max(order_purchase_timestamp)::date AS last_day
FROM raw.olist_orders
GROUP BY 1 ORDER BY 1
"""


@dataclass(frozen=True)
class Week:
    week: date
    orders: int
    delivered: int
    cancelled: int
    open: int


# --- small helpers ---------------------------------------------------------------------


def md_table(header: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    def cell(value: object) -> str:
        if isinstance(value, bool):
            return str(value).lower()
        if isinstance(value, float):
            return f"{value:.2f}"
        if isinstance(value, int | Decimal):
            return f"{value:,}"  # Postgres numerics keep their scale, e.g. 13,312,577.43
        return "" if value is None else str(value)

    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in rows]
    return "\n".join(lines)


def scalar(conn: Conn, statement: str) -> int:
    row = conn.execute(statement).fetchone()
    return int(str(row[0])) if row and row[0] is not None else 0


# --- sections --------------------------------------------------------------------------


def source_section() -> str:
    if not MANIFEST_PATH.exists():
        return "## 1. Source\n\n_No manifest committed yet._"
    manifest = read_manifest()
    rows = [(f.name, f.size_bytes, f.data_rows, f"`{f.sha256[:16]}…`") for f in manifest.values()]
    return (
        "## 1. Source\n\n"
        "Olist Brazilian E-Commerce Public Dataset (Kaggle `olistbr/brazilian-ecommerce`), "
        "CC BY-NC-SA 4.0. Files are checked against "
        f"`{MANIFEST_PATH.relative_to(REPO_ROOT)}` (full SHA-256 there) before every load.\n\n"
        + md_table(["File", "Bytes", "Data rows (CSV records)", "SHA-256 (prefix)"], rows)
    )


def load_section(conn: Conn) -> str:
    rows = conn.execute(
        "SELECT DISTINCT ON (table_name) table_name, rows_read, rows_loaded, rows_rejected, "
        "round(extract(epoch FROM finished_at - started_at)::numeric, 1)::float, "
        "to_char(finished_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI') "
        "FROM raw._load_log WHERE status = 'success' ORDER BY table_name, finished_at DESC"
    ).fetchall()
    rejects = conn.execute(
        "SELECT table_name, reason, count(*) FROM raw._load_rejects GROUP BY 1, 2 ORDER BY 1, 2"
    ).fetchall()
    text = (
        "## 2. Load results\n\n"
        "From `raw._load_log` (latest successful load per table). "
        "`read = loaded + rejected` is enforced by the loader.\n\n"
        + md_table(["Raw table", "Read", "Loaded", "Rejected", "Seconds", "Loaded at (UTC)"], rows)
    )
    if rejects:
        text += "\n\nRejected rows by reason (`raw._load_rejects`):\n\n" + md_table(
            ["Table", "Reason", "Rows"], rejects
        )
    else:
        text += "\n\n**No rows were rejected.**"
    return text


def null_section(conn: Conn) -> str:
    rows: Rows = []
    for spec in TABLES:
        counts = ", ".join(f'count("{name}")' for name in spec.header)
        row = conn.execute(f"SELECT count(*), {counts} FROM raw.{spec.table}").fetchone()
        assert row is not None
        total = int(str(row[0]))
        for name, non_null in zip(spec.header, row[1:], strict=True):
            nulls = total - int(str(non_null))
            if nulls:
                pct = 100 * nulls / total if total else 0.0
                flag = "**yes**" if pct > 1 else ""
                rows.append((spec.table, name, nulls, round(pct, 2), flag))
    return (
        "## 3. Null rates (raw)\n\n"
        "Only columns with at least one NULL are listed; every other column is fully populated. "
        "Empty CSV fields load as NULL.\n\n"
        + md_table(["Table", "Column", "NULLs", "% of rows", "> 1%"], rows)
    )


def key_section(conn: Conn) -> str:
    rows: Rows = []
    for table, key in NATURAL_KEYS:
        total, distinct = conn.execute(
            f"SELECT count(*), count(DISTINCT ({key})) FROM raw.{table}"
        ).fetchone() or (0, 0)
        rows.append((table, f"`{key}`", total, distinct, int(str(total)) - int(str(distinct))))
    return (
        "## 4. Key checks (raw)\n\n"
        "Rows vs distinct values of each candidate key. A non-zero last column means the "
        "column is not unique in raw; staging has to decide the grain.\n\n"
        + md_table(["Table", "Key", "Rows", "Distinct", "Rows - distinct"], rows)
    )


def issues_section(conn: Conn) -> str:
    rows = [(label, scalar(conn, stmt), handling) for label, stmt, handling in ISSUE_PROBES]
    return (
        "## 5. Data issues found and how they are handled\n\n"
        "Counted directly on raw. Real anomalies are kept and flagged, not deleted or failed "
        "as tests.\n\n" + md_table(["Check", "Count (raw)", "How the models handle it"], rows)
    )


def rules_section(conn: Conn) -> str:
    row = conn.execute(
        "SELECT as_of_date, core_window_start, core_window_end, outcome_maturity_days, "
        "maturity_reference_start, maturity_reference_end_exclusive, outcome_mature_through, "
        "rule_approved_on FROM marts.meta_as_of"
    ).fetchone()
    if row is None:
        return ""
    labels = ["As-of date", "Core window start", "Core window end", "Outcome maturity N (days)",
              "N reference period: purchases from", "N reference period: purchases before",
              "Outcomes count purchases through", "Rule approved on"]  # fmt: skip
    return "### Rules in force (from `marts.meta_as_of`)\n\n" + md_table(
        ["Setting", "Value"], list(zip(labels, row, strict=True))
    )


def models_section(conn: Conn) -> str:
    title = "## 7. Models: row counts, reconciliations and the maturity effect\n\n"
    if not dq_models.marts_built(conn):
        return title + "_Marts not built yet: run `make dbt-build`, then `make dq-report`._"
    p99 = conn.execute(dq_models.P99_SQL).fetchone() or (0, None, None, None, None)
    return (
        title
        + "### Headline figures (core window)\n\n"
        + md_table(["Figure", "Value"], dq_models.headline_rows(conn))
        + "\n\n### Reconciliations\n\n"
        + md_table(["Check", "Expected", "Actual", "Result"], dq_models.reconciliation_rows(conn))
        + "\n\n### Effect of the maturity flag on delivery and review metrics\n\n"
        + md_table(
            [
                "Orders",
                "With a delivery date",
                "Late rate",
                "Avg delivery days",
                "Avg review score",
            ],
            conn.execute(dq_models.MATURITY_EFFECT_SQL).fetchall(),
        )
        + f"\n\nN check: p99 purchase-to-delivery days over {p99[0]:,} delivered core orders "
        f"purchased {p99[3]} to before {p99[4]} (the reference period) is **{p99[1]}**; "
        f"N in force is **{p99[2]}** "
        "(test `assert_maturity_days_cover_p99`).\n\n### Rows per model\n\n"
        + md_table(["Schema", "Model", "Type", "Rows"], dq_models.model_row_counts(conn))
    )


def dbt_section(target_dir: Path) -> str:
    rows, description = dq_models.dbt_summary(target_dir)
    thresholded = dq_models.thresholded_tests(target_dir)
    text = "## 8. dbt build summary\n\n" + description
    if rows:
        text += "\n\n" + md_table(["Node type", "Status", "Count"], rows)
    text += "\n\n### Tests with a tolerance (severity warn, or `error_if` other than `!= 0`)\n\n"
    if thresholded:
        text += md_table(["Test", "Severity", "error_if"], thresholded)
    else:
        text += "None. Every data test is a hard error that fails on a single bad row."
    return text


def weekly(conn: Conn) -> list[Week]:
    weeks: list[Week] = []
    for week, orders, delivered, cancelled, still_open in conn.execute(WEEKLY_SQL).fetchall():
        assert isinstance(week, date)
        counts = (int(str(v)) for v in (orders, delivered, cancelled, still_open))
        weeks.append(Week(week, *counts))
    return weeks


def draw_chart(weeks: list[Week], path: Path) -> None:
    """Two panels: the whole range, and the last 20 weeks zoomed so the tail is readable."""
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": "#c3c2b7", "axes.linewidth": 0.8})
    fig, (full, zoom) = plt.subplots(
        2, 1, figsize=(11, 7), gridspec_kw={"height_ratios": [3, 2]}, facecolor="#fcfcfb"
    )
    for ax, subset, title in (
        (full, weeks, "Orders per week, whole range (all statuses)"),
        (zoom, weeks[-20:], "Last 20 weeks (zoom)"),
    ):
        ax.set_facecolor("#fcfcfb")
        bottom = [0] * len(subset)
        x = [w.week for w in subset]
        for attr, label, color in STATUS_GROUPS:
            values = [getattr(w, attr) for w in subset]
            ax.bar(x, values, width=5.6, bottom=bottom, color=color, label=label,
                   edgecolor="#fcfcfb", linewidth=0.6, align="edge")  # fmt: skip
            bottom = [b + v for b, v in zip(bottom, values, strict=True)]
        ax.set_title(title, loc="left", color="#0b0b0b", fontsize=10)
        ax.grid(axis="y", color="#e6e5e0", linewidth=0.6)
        ax.set_axisbelow(True)
        ax.tick_params(colors="#52514e")
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.set_ylabel("Orders (week starting Monday)", color="#52514e")
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    full.xaxis.set_major_locator(MonthLocator(bymonth=(1, 4, 7, 10)))  # type: ignore[no-untyped-call]
    full.xaxis.set_major_formatter(DateFormatter("%Y-%m"))  # type: ignore[no-untyped-call]
    zoom.xaxis.set_major_formatter(DateFormatter("%Y-%m-%d"))  # type: ignore[no-untyped-call]
    for w in weeks[-20:]:
        if 0 < w.orders < 100:  # label the thin weeks so their size is readable, not guessed
            zoom.annotate(f"{w.orders}", (w.week, w.orders), xytext=(8, 3),
                          textcoords="offset points", fontsize=8, color="#0b0b0b")  # fmt: skip
    full.legend(loc="upper left", frameon=False)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def tail_section(conn: Conn, weeks: list[Week]) -> str:
    def week_rows(subset: list[Week]) -> Rows:
        return [(w.week, w.orders, w.delivered, w.cancelled, w.open) for w in subset]

    header = ["Week starting", "Orders", "Delivered", "Canceled/unavailable", "In progress"]
    months = conn.execute(MONTHLY_SQL).fetchall()
    first, last = conn.execute(
        "SELECT min(order_purchase_timestamp), max(order_purchase_timestamp) FROM raw.olist_orders"
    ).fetchone() or (None, None)
    return (
        "## 6. Order volume over time: the as-of date and the 2016 / 2018 edges\n\n"
        f"Purchases run from **{first}** to **{last}**. Weeks start on Monday "
        "(`date_trunc('week', order_purchase_timestamp)`); all order statuses are counted.\n\n"
        f"![Orders per week]({CHART_PATH.relative_to(REPORT_PATH.parent)})\n\n"
        "### First 12 weeks\n\n" + md_table(header, week_rows(weeks[:12])) + "\n\n"
        "### Last 16 weeks\n\n" + md_table(header, week_rows(weeks[-16:])) + "\n\n"
        "### By month\n\n"
        + md_table(
            [
                "Month",
                "Orders",
                "Delivered",
                "Canceled/unavailable",
                "Days with orders",
                "First day",
                "Last day",
            ],
            months,
        )
        + "\n\n<details><summary>Every week</summary>\n\n"
        + md_table(header, week_rows(weeks))
        + "\n\n</details>"
    )


def build(
    conn: Conn,
    settings: PipelineSettings,
    chart_path: Path = CHART_PATH,
    dbt_target_dir: Path = dq_models.TARGET_DIR,
) -> str:
    weeks = weekly(conn)
    draw_chart(weeks, chart_path)
    notes = NOTES_PATH.read_text(encoding="utf-8").strip() if NOTES_PATH.exists() else ""
    generated = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    download = download_info(settings)
    parts = [
        "# Phase 1 data quality summary",
        f"Generated by `make dq-report` on {generated} from the `raw` schema and the dbt-built "
        f"schemas{download}. Numbers come from queries in `pipelines/src/coreops_pipelines/"
        "dq_report.py` and `dq_models.py`; the analyst notes are hand-written in "
        f"`{NOTES_PATH.relative_to(REPO_ROOT)}`.",
        "> **Status: Phase 1 final.** Tail rule, as-of date and maturity flag approved "
        "2026-11-13 and implemented in the dbt models.",
        notes or "_No analyst notes yet._",
        source_section(),
        load_section(conn),
        null_section(conn),
        key_section(conn),
        issues_section(conn),
        tail_section(conn, weeks),
        rules_section(conn) if dq_models.marts_built(conn) else "",
        models_section(conn),
        dbt_section(dbt_target_dir),
    ]
    return "\n\n".join(part for part in parts if part) + "\n"


def download_info(settings: PipelineSettings) -> str:
    """Provenance of the zip, from download.json in the configured DATA_DIR ("" if absent)."""
    info_path = settings.olist_dir / "download" / "download.json"
    if not info_path.exists():
        return ""
    info = json.loads(info_path.read_text())
    return f" (zip `{info['zip_sha256'][:16]}…`, obtained via {info['method']})"


def main() -> None:
    settings = PipelineSettings()  # values come from .env / the environment
    configure_logging(settings.log_level)
    with psycopg.connect(settings.dbt_conninfo()) as conn:
        REPORT_PATH.write_text(build(conn, settings), encoding="utf-8")
    log.info("dq_report_written", report=str(REPORT_PATH), chart=str(CHART_PATH))


if __name__ == "__main__":
    main()
