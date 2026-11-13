"""Tests for the data quality report, built from the synthetic fixtures in a test database."""

import itertools
import json
from decimal import Decimal
from pathlib import Path

import psycopg

from coreops_pipelines import dq_report, load, roles
from coreops_pipelines.config import PipelineSettings

FIXTURES = Path(__file__).parent / "fixtures" / "olist"


def test_md_table_formats_numbers_and_nulls() -> None:
    table = dq_report.md_table(["a", "b", "c"], [(1234, 0.5, None)])
    assert table.splitlines() == ["| a | b | c |", "|---|---|---|", "| 1,234 | 0.50 |  |"]


def test_md_table_groups_postgres_numerics_and_keeps_their_scale() -> None:
    row = (Decimal("13312577.43"), Decimal("97891"), Decimal("0.0705"), True)
    assert dq_report.md_table(["a", "b", "c", "d"], [row]).splitlines()[2] == (
        "| 13,312,577.43 | 97,891 | 0.0705 | true |"
    )


def test_report_counts_fixture_edge_cases(db_settings: PipelineSettings, tmp_path: Path) -> None:
    roles.apply(db_settings)
    load.run(db_settings, source=FIXTURES, force=True)
    chart = tmp_path / "chart.png"
    with psycopg.connect(db_settings.dbt_conninfo()) as conn:
        report = dq_report.build(conn, db_settings, chart_path=chart)
        weeks = dq_report.weekly(conn)
    assert chart.stat().st_size > 10_000
    assert sum(w.orders for w in weeks) == 24
    # Zero-order weeks are present, so the calendar is unbroken.
    assert all((b.week - a.week).days == 7 for a, b in itertools.pairwise(weeks))
    assert any(w.orders == 0 for w in weeks)
    assert all(w.orders == w.delivered + w.cancelled + w.open for w in weeks)
    assert "| Review ids used on more than one order | 1 |" in report
    assert "| Product categories with no English translation | 1 |" in report
    assert "| Orders delivered to the customer before the carrier picked them up | 1 |" in report
    assert "| olist_order_items | price: not a number: 'abc' | 1 |" in report
    assert "| 2018-10 | 1 | 0 | 1 |" in report  # the tail month


def write_download_json(settings: PipelineSettings, method: str) -> None:
    info_dir = settings.olist_dir / "download"
    info_dir.mkdir(parents=True)
    info = {"zip_sha256": "ab" * 32, "method": method}
    (info_dir / "download.json").write_text(json.dumps(info))


def test_download_info_reads_the_configured_data_dir(settings: PipelineSettings) -> None:
    # Regression: it used to build its own PipelineSettings() from .env, which fails
    # in CI (no .env) and locally read the real DATA_DIR instead of the test's.
    write_download_json(settings, "kaggle api")
    assert dq_report.download_info(settings) == f" (zip `{'ab' * 8}…`, obtained via kaggle api)"


def test_download_info_is_empty_without_a_download(settings: PipelineSettings) -> None:
    assert dq_report.download_info(settings) == ""


def test_dbt_section_without_artifacts_says_how_to_get_them(tmp_path: Path) -> None:
    text = dq_report.dbt_section(tmp_path)
    assert "run `make dbt-build`" in text
    assert "None. Every data test is a hard error" in text


def test_dbt_summary_counts_by_type_and_status_and_lists_tolerant_tests(tmp_path: Path) -> None:
    results = {
        "metadata": {"dbt_version": "1.12.7", "generated_at": "2026-11-13T10:09:55.1Z"},
        "args": {"which": "build", "select": []},
        "elapsed_time": 2.4,
        "results": [
            {"unique_id": "model.coreops.fct_orders", "status": "success"},
            {"unique_id": "test.coreops.unique_x", "status": "pass"},
            {"unique_id": "test.coreops.unique_y", "status": "pass"},
            {"unique_id": "unit_test.coreops.m.t", "status": "fail"},
        ],
    }
    strict = {"severity": "ERROR", "error_if": "!= 0"}
    lenient = {"severity": "warn", "error_if": "!= 0"}
    manifest = {
        "nodes": {
            "test.a": {"resource_type": "test", "name": "strict", "config": strict},
            "test.b": {"resource_type": "test", "name": "lenient", "config": lenient},
            "model.c": {"resource_type": "model", "name": "fct_orders", "config": {}},
        }
    }
    (tmp_path / "run_results.json").write_text(json.dumps(results))
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    text = dq_report.dbt_section(tmp_path)
    assert "From the last `dbt build` (every node), dbt 1.12.7" in text
    assert "| test | pass | 2 |" in text
    assert "| unit_test | fail | 1 |" in text
    assert "| lenient | warn | != 0 |" in text
    assert "strict" not in text
