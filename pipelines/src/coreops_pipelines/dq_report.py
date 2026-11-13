"""Write docs/phase-reports/phase-1-data-quality.md (and its chart) from live queries on `raw`.

Usage:
    uv run python -m coreops_pipelines.dq_report      (or: make dq-report)

Every number in the report comes from a query in this module, so rerunning
it after a reload reproduces the document. Hand-written commentary (the
proposed tail rule and its reasoning) lives in
docs/phase-reports/phase-1/dq-notes.md and is pasted in unchanged; this
script never edits it.

The model-level sections (staging / marts row counts, reconciliations, dbt
test results) are added after the tail rule is approved and the marts exist.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # file output only, no display

import matplotlib.pyplot as plt
import psycopg
import structlog
from matplotlib.dates import DateFormatter, MonthLocator
from matplotlib.ticker import MaxNLocator

from coreops_core.logging import configure_logging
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

# Data issues worth knowing before modelling. Each is (label, SQL returning one count).
ISSUE_PROBES: tuple[tuple[str, str], ...] = (
    (
        "Products with no category",
        "SELECT count(*) FROM raw.olist_products WHERE product_category_name IS NULL",
    ),
    (
        "Product categories with no English translation",
        "SELECT count(DISTINCT p.product_category_name) FROM raw.olist_products p "
        "LEFT JOIN raw.product_category_name_translation t USING (product_category_name) "
        "WHERE p.product_category_name IS NOT NULL AND t.product_category_name IS NULL",
    ),
    (
        "Orders `delivered` with no customer delivery date",
        "SELECT count(*) FROM raw.olist_orders WHERE order_status = 'delivered' "
        "AND order_delivered_customer_date IS NULL",
    ),
    (
        "Orders `delivered` with no approval time",
        "SELECT count(*) FROM raw.olist_orders WHERE order_status = 'delivered' "
        "AND order_approved_at IS NULL",
    ),
    (
        "Orders delivered to the customer before the carrier picked them up",
        "SELECT count(*) FROM raw.olist_orders "
        "WHERE order_delivered_customer_date < order_delivered_carrier_date",
    ),
    (
        "Orders handed to the carrier before purchase",
        "SELECT count(*) FROM raw.olist_orders "
        "WHERE order_delivered_carrier_date < order_purchase_timestamp",
    ),
    (
        "Orders with no items",
        "SELECT count(*) FROM raw.olist_orders o WHERE NOT EXISTS "
        "(SELECT 1 FROM raw.olist_order_items i WHERE i.order_id = o.order_id)",
    ),
    (
        "Orders with no payment",
        "SELECT count(*) FROM raw.olist_orders o WHERE NOT EXISTS "
        "(SELECT 1 FROM raw.olist_order_payments p WHERE p.order_id = o.order_id)",
    ),
    (
        "Orders with more than one review",
        "SELECT count(*) FROM (SELECT order_id FROM raw.olist_order_reviews "
        "GROUP BY order_id HAVING count(*) > 1) x",
    ),
    (
        "Review ids used on more than one order",
        "SELECT count(*) FROM (SELECT review_id FROM raw.olist_order_reviews "
        "GROUP BY review_id HAVING count(DISTINCT order_id) > 1) x",
    ),
    (
        "Payments of type `not_defined`",
        "SELECT count(*) FROM raw.olist_order_payments WHERE payment_type = 'not_defined'",
    ),
    (
        "Items with price <= 0",
        "SELECT count(*) FROM raw.olist_order_items WHERE price <= 0",
    ),
    (
        "Geolocation points outside Brazil's bounding box (lat -34..6, lng -74..-34)",
        "SELECT count(*) FROM raw.olist_geolocation WHERE geolocation_lat NOT BETWEEN -34 AND 6 "
        "OR geolocation_lng NOT BETWEEN -74 AND -34",
    ),
    (
        "Customer zip prefixes not found in geolocation",
        "SELECT count(DISTINCT c.customer_zip_code_prefix) FROM raw.olist_customers c "
        "WHERE NOT EXISTS (SELECT 1 FROM raw.olist_geolocation g "
        "WHERE g.geolocation_zip_code_prefix = c.customer_zip_code_prefix)",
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
        if isinstance(value, float):
            return f"{value:.2f}"
        if isinstance(value, int):
            return f"{value:,}"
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
    rows = [(label, scalar(conn, statement)) for label, statement in ISSUE_PROBES]
    return (
        "## 5. Data issues found\n\n"
        "Counted directly on raw. How each is handled is decided in staging/intermediate "
        "(after the tail rule is approved) and recorded here then.\n\n"
        + md_table(["Check", "Count"], rows)
    )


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


def build(conn: Conn, settings: PipelineSettings, chart_path: Path = CHART_PATH) -> str:
    weeks = weekly(conn)
    draw_chart(weeks, chart_path)
    notes = NOTES_PATH.read_text(encoding="utf-8").strip() if NOTES_PATH.exists() else ""
    generated = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    download = download_info(settings)
    parts = [
        "# Phase 1 data quality summary",
        f"Generated by `make dq-report` on {generated} from the `raw` schema"
        f"{download}. Numbers come from queries in `pipelines/src/coreops_pipelines/"
        "dq_report.py`; the analyst notes are hand-written in "
        f"`{NOTES_PATH.relative_to(REPO_ROOT)}`.",
        "> **Status: checkpoint draft.** Raw data only. Staging, intermediate and mart "
        "sections are added after the as-of date and tail rule are approved.",
        notes or "_No analyst notes yet._",
        source_section(),
        load_section(conn),
        null_section(conn),
        key_section(conn),
        issues_section(conn),
        tail_section(conn, weeks),
    ]
    return "\n\n".join(parts) + "\n"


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
