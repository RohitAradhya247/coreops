"""Tests for the data quality report, built from the synthetic fixtures in a test database."""

import itertools
from pathlib import Path

import psycopg

from coreops_pipelines import dq_report, load, roles
from coreops_pipelines.config import PipelineSettings

FIXTURES = Path(__file__).parent / "fixtures" / "olist"


def test_md_table_formats_numbers_and_nulls() -> None:
    table = dq_report.md_table(["a", "b", "c"], [(1234, 0.5, None)])
    assert table.splitlines() == ["| a | b | c |", "|---|---|---|", "| 1,234 | 0.50 |  |"]


def test_report_counts_fixture_edge_cases(db_settings: PipelineSettings, tmp_path: Path) -> None:
    roles.apply(db_settings)
    load.run(db_settings, source=FIXTURES, force=True)
    chart = tmp_path / "chart.png"
    with psycopg.connect(db_settings.dbt_conninfo()) as conn:
        report = dq_report.build(conn, chart_path=chart)
        weeks = dq_report.weekly(conn)
    assert chart.stat().st_size > 10_000
    assert sum(w.orders for w in weeks) == 20
    # Zero-order weeks are present, so the calendar is unbroken.
    assert all((b.week - a.week).days == 7 for a, b in itertools.pairwise(weeks))
    assert any(w.orders == 0 for w in weeks)
    assert all(w.orders == w.delivered + w.cancelled + w.open for w in weeks)
    assert "| Review ids used on more than one order | 1 |" in report
    assert "| Product categories with no English translation | 1 |" in report
    assert "| Orders delivered to the customer before the carrier picked them up | 1 |" in report
    assert "| olist_order_items | price: not a number: 'abc' | 1 |" in report
    assert "| 2018-10 | 1 | 0 | 1 |" in report  # the tail month
