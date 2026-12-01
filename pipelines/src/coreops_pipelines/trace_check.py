"""Prove every dashboard chart's documented SQL gives the same numbers as the API it calls.

Usage:
    uv run python -m coreops_pipelines.trace_check      (or: make trace-check)

Reads apps/web/src/lib/trace/charts.json (the chart registry). For each chart with a `check`, it
runs the chart's SQL on the marts as the API role in read-only transactions, with the default
filters (the core window from marts.meta_as_of, plus the check's own parameters), calls the same
endpoint on the API as the demo analyst, and compares the numbers. Money is compared exactly;
other numbers to 1e-9. Logs one line per chart and exits non-zero if any chart differs.
See docs/plans/phase-3.md, section 6.
"""

import json
import math
import re
import subprocess
import sys
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import psycopg
import structlog
from psycopg.rows import dict_row
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from coreops_core.logging import configure_logging
from coreops_pipelines.config import PipelineSettings

log = structlog.get_logger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[3]
WEB_DIR = REPO_ROOT / "apps" / "web"
REGISTRY = WEB_DIR / "src" / "lib" / "trace" / "charts.json"
# Runs the Sales page's own headline-AOV code (src/lib/format/numbers.ts) under Node.
HEADLINE_AOV_SCRIPT = WEB_DIR / "scripts" / "headline-aov.mjs"
BIND = re.compile(r"(?<![:\w]):(date_from|date_to)\b")


class TraceSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    trace_api_url: str = "http://localhost:8001"
    demo_analyst_password: SecretStr


class ApiClient:
    """Just enough HTTP for two calls (standard library, so no new dependency)."""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.token: str | None = None

    def _send(self, request: Request) -> Any:
        if self.token:
            request.add_header("Authorization", f"Bearer {self.token}")
        with urlopen(request, timeout=60) as response:
            return json.loads(response.read())

    def login(self, email: str, password: str) -> None:
        body = urlencode({"username": email, "password": password}).encode()
        request = Request(f"{self.base_url}/v1/auth/login", data=body, method="POST")
        request.add_header("Content-Type", "application/x-www-form-urlencoded")
        self.token = self._send(request)["access_token"]

    def get(self, path: str, params: dict[str, Any]) -> Any:
        return self._send(Request(f"{self.base_url}{path}?{urlencode(params)}"))


@dataclass(frozen=True)
class Outcome:
    chart: str
    compared: int
    differences: list[str]


def to_psycopg(sql: str) -> str:
    """`:date_from` → `%(date_from)s`, leaving `::date` casts alone."""
    return BIND.sub(r"%(\1)s", sql)


def same(field: str, api: Any, sql: Any) -> bool:
    """Money (…_brl) exactly to the cent; integers exactly; other numbers to 1e-9."""
    if api is None or sql is None:
        return api is None and sql is None
    if field.endswith("_brl"):
        return Decimal(str(api)).quantize(Decimal("0.01")) == Decimal(str(sql)).quantize(
            Decimal("0.01")
        )
    return math.isclose(float(api), float(sql), rel_tol=1e-9, abs_tol=1e-9)


def key_of(row: dict[str, Any], key: str | list[str] | None) -> str:
    if key is None:
        return "(all)"
    keys = [key] if isinstance(key, str) else key
    return "|".join(str(row[k]) for k in keys)


def compare_rows(
    api_rows: list[dict[str, Any]],
    sql_rows: list[dict[str, Any]],
    check: dict[str, Any],
) -> tuple[int, list[str]]:
    """Match rows by key and compare fields. `subset`/`paged`: only SQL rows must match."""
    key, fields = check.get("key"), check["fields"]
    api_by_key = {key_of(r, key): r for r in api_rows}
    sql_by_key = {key_of(r, key): r for r in sql_rows}
    differences = []
    if (
        not check.get("subset")
        and not check.get("paged")
        and api_by_key.keys() != sql_by_key.keys()
    ):
        differences.append(f"row keys differ: api {len(api_by_key)} vs sql {len(sql_by_key)}")
    compared = 0
    for k, sql_row in sql_by_key.items():
        api_row = api_by_key.get(k)
        if api_row is None:
            differences.append(f"{k}: missing from the API")
            continue
        for field in fields:
            compared += 1
            if not same(field, api_row[field], sql_row[field]):
                differences.append(f"{k}.{field}: api {api_row[field]} vs sql {sql_row[field]}")
    return compared, differences


def compare_sum(
    api_rows: list[dict[str, Any]], sql_row: dict[str, Any], fields: list[str]
) -> tuple[int, list[str]]:
    differences = []
    for field in fields:
        total = sum((Decimal(str(r[field])) for r in api_rows), Decimal(0))
        if not same(field, total, sql_row[field]):
            differences.append(f"sum({field}): api {total} vs sql {sql_row[field]}")
    return len(fields), differences


def compare_score_counts(
    api_rows: list[dict[str, Any]], sql_rows: list[dict[str, Any]]
) -> tuple[int, list[str]]:
    counts = api_rows[0]["score_counts"] if api_rows else {}
    differences = [
        f"score {r['review_score']}: api {counts.get(str(r['review_score']))} vs sql {r['reviews']}"
        for r in sql_rows
        if counts.get(str(r["review_score"])) != r["reviews"]
    ]
    return len(sql_rows), differences


def web_headline_aov(rows: list[dict[str, Any]]) -> str | None:
    """The page's AOV for these /v1/sales/daily rows, computed by the web app's own function."""
    done = subprocess.run(
        ["node", "--no-warnings", str(HEADLINE_AOV_SCRIPT)],
        input=json.dumps(rows),
        capture_output=True,
        text=True,
        check=True,
        cwd=WEB_DIR,
    )
    aov: str | None = json.loads(done.stdout)["aov"]
    return aov


def compare_aov(web: str | None, sql: Any, label: str) -> list[str]:
    """Exactly to the cent: the web's string against SQL's round(Σgmv / Σgmv_orders, 2)."""
    sql_text = None if sql is None else str(Decimal(str(sql)).quantize(Decimal("0.01")))
    return [] if web == sql_text else [f"aov {label}: web {web} vs sql {sql_text}"]


def check_aov_views(
    chart: dict[str, Any], conn: psycopg.Connection[Any], api: ApiClient, window: dict[str, str]
) -> tuple[int, list[str]]:
    """Headline AOV for each listed view (default first), page code vs SQL."""
    differences: list[str] = []
    views = chart["check"].get("aov_views", [])
    for view in views:
        params = {**window, **view}
        rows = api.get(chart["endpoint"], {**chart["fixed"], **params})["data"]
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(to_psycopg(chart["sql"]), params)
            sql_aov = cur.fetchone()["aov_brl"]  # type: ignore[index]
        label = f"{params['date_from']}..{params['date_to']}"
        differences += compare_aov(web_headline_aov(rows), sql_aov, label)
        log.info("trace_check_aov", view=label, sql=str(sql_aov))
    return len(views), differences


PERIOD_DAYS = 90


def overview_periods(
    as_of: date, mature_through: date, core_start: date
) -> dict[str, dict[str, str]]:
    """The Overview page's periods (apps/web/src/lib/overview.ts), resolved the same way.

    Sales periods end on the as-of date, outcome periods on the maturity cut-off; each is 90
    days, against the 90 days before, never starting before the core window.
    """

    def pair(end: date) -> tuple[dict[str, str], dict[str, str]]:
        def span(first: date, last: date) -> dict[str, str]:
            return {"date_from": max(first, core_start).isoformat(), "date_to": last.isoformat()}

        current = span(end - timedelta(days=PERIOD_DAYS - 1), end)
        previous = span(
            end - timedelta(days=2 * PERIOD_DAYS - 1), end - timedelta(days=PERIOD_DAYS)
        )
        return current, previous

    sales_current, sales_previous = pair(as_of)
    outcome_current, outcome_previous = pair(mature_through)
    return {
        "sales_current": sales_current,
        "sales_previous": sales_previous,
        "outcome_current": outcome_current,
        "outcome_previous": outcome_previous,
    }


def windows_for(
    chart: dict[str, Any], core: dict[str, str], periods: dict[str, dict[str, str]]
) -> list[tuple[str, dict[str, str]]]:
    """The date ranges one chart is checked over: its listed periods, or the core window."""
    names = chart["check"].get("periods")
    if not names:
        return [(chart["id"], core)]
    return [(f"{chart['id']}[{name}]", periods[name]) for name in names]


def check_chart(
    chart: dict[str, Any], conn: psycopg.Connection[Any], api: ApiClient, window: dict[str, str]
) -> Outcome:
    check = chart["check"]
    extra = check.get("query", {})
    params = {**window, **{k: v for k, v in extra.items() if k in ("date_from", "date_to")}}
    query = (
        {**chart["fixed"], **params, **extra}
        if chart["endpoint"] != "/v1/sellers"
        else {**chart["fixed"], **extra}
    )
    api_rows: list[dict[str, Any]] = api.get(chart["endpoint"], query)["data"]
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(to_psycopg(chart["sql"]), params)
        sql_rows = cur.fetchall()
    if check["kind"] == "sum":
        compared, differences = compare_sum(api_rows, sql_rows[0], check["fields"])
        aov_compared, aov_differences = check_aov_views(chart, conn, api, window)
        compared, differences = compared + aov_compared, differences + aov_differences
    elif check["kind"] == "score_counts":
        compared, differences = compare_score_counts(api_rows, sql_rows)
    else:
        compared, differences = compare_rows(api_rows, sql_rows, check)
    return Outcome(chart["id"], compared, differences)


def main() -> int:
    configure_logging()
    settings, trace = PipelineSettings(), TraceSettings()
    charts = [c for c in json.loads(REGISTRY.read_text())["charts"] if c.get("check")]
    api = ApiClient(trace.trace_api_url)
    api.login("analyst@coreops.example", trace.demo_analyst_password.get_secret_value())
    with psycopg.connect(settings.app_conninfo(), autocommit=True) as conn:
        # Phase 1's read-only chatbot role is retired; the API role reads the marts in
        # read-only transactions instead, so the chart SQL still can't change anything.
        conn.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        with conn.cursor() as cur:
            cur.execute(
                "SELECT core_window_start, core_window_end, as_of_date, outcome_mature_through"
                " FROM marts.meta_as_of"
            )
            start, end, as_of, mature_through = cur.fetchone()  # type: ignore[misc]
        core = {"date_from": start.isoformat(), "date_to": end.isoformat()}
        periods = overview_periods(as_of, mature_through, start)
        outcomes = [
            replace(check_chart(c, conn, api, window), chart=label)
            for c in charts
            for label, window in windows_for(c, core, periods)
        ]
    for o in outcomes:
        if o.differences:
            log.error("trace_check_differs", chart=o.chart, differences=o.differences[:10])
        else:
            log.info("trace_check_matches", chart=o.chart, values_compared=o.compared)
    failed = [o.chart for o in outcomes if o.differences]
    log.info("trace_check_done", charts=len(outcomes), failed=failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
