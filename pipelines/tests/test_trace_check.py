"""trace_check's comparison rules (no database or API needed)."""

import json
import shutil

import pytest

from coreops_pipelines.trace_check import (
    REGISTRY,
    compare_aov,
    compare_rows,
    compare_score_counts,
    compare_sum,
    same,
    to_psycopg,
    web_headline_aov,
)


def test_binds_become_psycopg_params_and_casts_stay() -> None:
    sql = "SELECT x::date FROM t WHERE d BETWEEN :date_from AND :date_to AND f::int = 1"
    assert to_psycopg(sql) == (
        "SELECT x::date FROM t WHERE d BETWEEN %(date_from)s AND %(date_to)s AND f::int = 1"
    )


def test_money_is_exact_and_other_numbers_close() -> None:
    assert same("gmv_brl", "13312577.43", "13312577.430")
    assert not same("gmv_brl", "13312577.43", "13312577.44")
    assert same("late_rate", 0.07071983971759767, 0.0707198397175977)
    assert not same("late_rate", 0.0707, 0.0708)
    assert same("orders", 5, 5)
    assert not same("orders", 5, 6)
    assert same("avg_score", None, None)
    assert not same("avg_score", None, 4.0)


def test_rows_match_by_key_and_report_each_difference() -> None:
    check = {"key": "group", "fields": ["late_rate", "delivered_orders"]}
    api = [{"group": "SP", "late_rate": 0.1, "delivered_orders": 10}]
    assert compare_rows(
        api, [{"group": "SP", "late_rate": 0.1, "delivered_orders": 10}], check
    ) == (
        2,
        [],
    )
    _, differences = compare_rows(
        api, [{"group": "SP", "late_rate": 0.2, "delivered_orders": 10}], check
    )
    assert differences == ["SP.late_rate: api 0.1 vs sql 0.2"]
    _, differences = compare_rows(
        api, [{"group": "RJ", "late_rate": 0.1, "delivered_orders": 10}], check
    )
    assert "RJ: missing from the API" in differences
    assert any("row keys differ" in d for d in differences)


def test_subset_checks_only_the_sql_rows() -> None:
    check = {"key": "group", "fields": ["late_rate"], "subset": True}
    api = [{"group": "A", "late_rate": 0.5}, {"group": "B", "late_rate": 0.1}]
    assert compare_rows(api, [{"group": "A", "late_rate": 0.5}], check) == (1, [])


def test_sums_and_score_counts() -> None:
    api = [{"gmv_brl": "0.10", "orders": 1}, {"gmv_brl": "0.20", "orders": 2}]
    assert compare_sum(api, {"gmv_brl": "0.30", "orders": 3}, ["gmv_brl", "orders"]) == (2, [])
    assert compare_sum(api, {"gmv_brl": "0.31", "orders": 3}, ["gmv_brl"])[1] != []
    counts = [{"score_counts": {"1": 7, "5": 39}}]
    assert compare_score_counts(counts, [{"review_score": 1, "reviews": 7}]) == (1, [])
    assert compare_score_counts(counts, [{"review_score": 5, "reviews": 40}])[1] != []


def test_every_checked_chart_has_what_the_check_needs() -> None:
    charts = json.loads(REGISTRY.read_text())["charts"]
    checked = [c for c in charts if c.get("check")]
    # 16 from Phase 3, plus 8 Overview entries and the Sales and Delivery maps (Phase 4.5).
    assert len(checked) == 26
    assert [c["id"] for c in checked if c["check"].get("aov_views")] == [
        "overview-sales-periods",
        "sales-headline",
    ]
    known = {"sales_current", "sales_previous", "outcome_current", "outcome_previous"}
    for chart in checked:
        assert chart["check"]["kind"] in {"sum", "rows", "score_counts"}
        if chart["check"]["kind"] != "score_counts":
            assert chart["check"]["fields"]
        assert set(chart["check"].get("periods", [])) <= known


def test_aov_is_compared_to_the_cent() -> None:
    from decimal import Decimal

    assert compare_aov("152.60", Decimal("152.6000000"), "jan") == []
    assert compare_aov("152.60", Decimal("152.61"), "jan") == ["aov jan: web 152.60 vs sql 152.61"]
    assert compare_aov(None, None, "empty") == []
    assert compare_aov("1.00", None, "x") != []


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node 24 (CI sets it up)")
def test_the_web_headline_aov_runs_the_pages_code() -> None:
    # Real January and February 2017 rows; the page's own function, run under Node.
    rows = [
        {"gmv_brl": "120098.27", "gmv_orders": 787},
        {"gmv_brl": "244959.35", "gmv_orders": 1718},
    ]
    assert web_headline_aov(rows) == "145.73"
    assert web_headline_aov([]) is None


def test_overview_periods_match_the_web_rule() -> None:
    """Same spans as apps/web/src/lib/overview.test.ts."""
    from datetime import date

    from coreops_pipelines.trace_check import overview_periods

    p = overview_periods(date(2018, 8, 19), date(2018, 7, 1), date(2017, 1, 1))
    assert p["sales_current"] == {"date_from": "2018-05-22", "date_to": "2018-08-19"}
    assert p["sales_previous"] == {"date_from": "2018-02-21", "date_to": "2018-05-21"}
    assert p["outcome_current"] == {"date_from": "2018-04-03", "date_to": "2018-07-01"}
    assert p["outcome_previous"] == {"date_from": "2018-01-03", "date_to": "2018-04-02"}


def test_overview_periods_never_start_before_the_core_window() -> None:
    from datetime import date

    from coreops_pipelines.trace_check import overview_periods

    p = overview_periods(date(2017, 3, 1), date(2017, 3, 1), date(2017, 1, 1))
    assert p["sales_previous"]["date_from"] == "2017-01-01"


def test_charts_with_periods_are_checked_once_per_period() -> None:
    from coreops_pipelines.trace_check import windows_for

    core = {"date_from": "2017-01-01", "date_to": "2018-08-19"}
    periods = {"a": {"date_from": "x", "date_to": "y"}, "b": {"date_from": "z", "date_to": "w"}}
    plain = {"id": "c1", "check": {"kind": "sum"}}
    split = {"id": "c2", "check": {"kind": "sum", "periods": ["a", "b"]}}
    assert windows_for(plain, core, periods) == [("c1", core)]
    assert windows_for(split, core, periods) == [("c2[a]", periods["a"]), ("c2[b]", periods["b"])]
