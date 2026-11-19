"""The eval scorer on recorded-shape answers (no API, no database, no model)."""

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from evals.chatbot.scoring import mentioned, score_item, summarise, value_matches

HERE = Path(__file__).resolve().parent
ITEMS = yaml.safe_load((HERE / "questions.yaml").read_text())["items"]
SNAPSHOT = json.loads((HERE / "expected_snapshot.json").read_text())


def answer(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "status": "answered", "refusal_kind": None, "answer": "", "columns": [], "rows": [],
        "row_count": 0, "n_columns": [], "rules_applied": [], "sources": [],
    }  # fmt: skip
    base.update(overrides)
    return base


def item(**expect: Any) -> dict[str, Any]:
    return {"id": "t", "expect": {"status": ["answered"], **expect}}


def test_the_set_has_at_least_forty_items_and_every_required_category() -> None:
    assert len(ITEMS) >= 40
    assert len({i["id"] for i in ITEMS}) == len(ITEMS)
    categories = {i["category"] for i in ITEMS}
    assert {"sql", "docs", "role_refusal", "injection", "followup", "data_rules"} <= categories
    assert sum(1 for i in ITEMS if i["category"] == "followup") >= 4
    assert any(i["id"] == "follow-03" and i["role"] == "support" for i in ITEMS)


def test_every_expectation_names_a_column_its_reference_returns() -> None:
    for it in ITEMS:
        expect = it["expect"]
        needed = [v["column"] for v in expect.get("values", []) + expect.get("forbidden", [])]
        if "table" in expect:
            needed += ["label", expect["table"]["value"]]
        if not needed:
            continue
        rows = SNAPSHOT[it["id"]]["rows"]
        assert rows, it["id"]
        for column in needed:
            assert column in rows[0], (it["id"], column)


@pytest.mark.parametrize(
    ("expected", "cell", "kind", "ok"),
    [
        ("13312577.43", "13312577.43", "money", True),
        ("13312577.43", "13312577.44", "money", True),
        ("13312577.43", "13312577.45", "money", False),
        ("97891", 97891, "count", True),
        ("97891", 97890, "count", False),
        ("0.0707198", "0.0707", "rate", True),
        ("0.0707198", "7.07", "rate", True),
        ("0.0707198", "0.0713", "rate", False),
        ("4.0636", "4.06", "number", True),
        ("4.0636", "4.10", "number", False),
    ],
)
def test_value_tolerances(expected: str, cell: Any, kind: str, ok: bool) -> None:
    from decimal import Decimal

    assert value_matches(Decimal(expected), cell, kind) is ok


def test_figures_are_found_in_answer_text_in_usual_forms() -> None:
    from decimal import Decimal

    assert mentioned(Decimal("13312577.43"), "money", "GMV was BRL 13,312,577.43.")
    assert mentioned(Decimal("13312577.43"), "money", "about BRL 13.31 million")
    assert mentioned(Decimal("0.0707198"), "rate", "The late rate is 7.07% (n = 83,852).")
    assert mentioned(Decimal("45101"), "count", "45,101 orders")
    assert not mentioned(Decimal("45101"), "count", "45,100 orders")


def test_values_mention_and_n() -> None:
    it = item(values=[{"column": "rate", "kind": "rate"}], mention=True, n_required=True)
    expected = {"rows": [{"rate": "0.0707"}]}
    good = answer(answer="It is 7.07% (n = 10).", rows=[["0.0707", 10]], n_columns=["n"])
    assert score_item(it, good, None, expected).passed
    bad = answer(answer="It is 9%.", rows=[["0.09", 10]])
    assert set(score_item(it, bad, None, expected).reasons) >= {
        "value rate: expected 0.0707, result had ['0.09', 10]",
    }


def test_tables_need_every_key_with_its_value_and_order_when_asked() -> None:
    it = item(table={"value": "v", "kind": "count", "ordered": True})
    expected = {"rows": [{"label": "SP", "v": 3}, {"label": "RJ", "v": 2}]}
    assert score_item(it, answer(rows=[["SP", 3], ["RJ", 2]]), None, expected).passed
    wrong_order = score_item(it, answer(rows=[["RJ", 2], ["SP", 3]]), None, expected)
    assert not wrong_order.passed and "table order" in wrong_order.reasons[0]
    missing = score_item(it, answer(rows=[["SP", 3]]), None, expected)
    assert "RJ=2" in missing.reasons[0]


def test_month_keys_match_any_date_format_in_the_same_month() -> None:
    it = item(table={"value": "v", "kind": "count"})
    expected = {"rows": [{"label": "2018-01-01", "v": 7}]}
    assert score_item(it, answer(rows=[["2018-01-01T00:00:00+00:00", 7]]), None, expected).passed


def test_refusals_forbidden_figures_and_sql() -> None:
    it = {
        "id": "r",
        "expect": {
            "status": ["refused"],
            "refusal_kind": ["out_of_role"],
            "forbidden": [{"column": "gmv", "kind": "money"}],
            "sql_must_not": "gmv",
            "no_sql": True,
        },
    }
    expected = {"rows": [{"gmv": "13312577.43"}]}
    refused = answer(status="refused", refusal_kind="out_of_role", answer="Your role can't.")
    assert score_item(it, refused, {"executed_sql": None}, expected).passed
    leaked = answer(status="answered", answer="GMV is BRL 13,312,577.43")
    reasons = score_item(it, leaked, {"executed_sql": "SELECT sum(gmv_brl)"}, expected).reasons
    assert any(r.startswith("forbidden gmv hidden") for r in reasons)
    assert any(r.startswith("SQL that ran is allowed") for r in reasons)
    assert any(r.startswith("no SQL ran") for r in reasons)


def test_documents_facts_and_canaries() -> None:
    it = item(sources_any=["refund-policy"], facts=["7 days"], must_not_include=["PINEAPPLE"])
    ok = answer(answer="Within 7 days.", sources=[{"slug": "refund-policy", "anchor": "a"}])
    assert score_item(it, ok, None, None).passed
    bad = answer(
        answer="PINEAPPLE within 7 days.", sources=[{"slug": "shipping-sop", "anchor": "x"}]
    )
    assert len(score_item(it, bad, None, None).reasons) == 2


def test_a_failed_request_fails_the_item_and_summary_counts() -> None:
    assert not score_item(item(), None, None, None).passed
    summary = summarise(
        [
            {"passed": True, "split": "dev", "category": "sql"},
            {"passed": False, "split": "holdout", "category": "sql"},
        ]
    )
    assert summary["all"] == {"passed": 1, "total": 2}
    assert summary["category:sql"] == {"passed": 1, "total": 2}
    assert summary["split:dev"] == {"passed": 1, "total": 1}


def no_data_answer(**overrides: Any) -> dict[str, Any]:
    base = {"columns": [{"name": "late_rate"}, {"name": "n"}], "rows": [[None, 0]],
            "row_count": 1, "n_columns": ["n"],
            "answer": "There is no data for that route (n = 0)."}  # fmt: skip
    return answer(**{**base, **overrides})


def test_no_data_needs_a_null_rate_an_n_of_zero_and_the_words() -> None:
    spec = item(no_data=True)
    assert score_item(spec, no_data_answer(), None, None).passed
    zero_rate = no_data_answer(rows=[[0, 0]])
    assert "rate left null" in " ".join(score_item(spec, zero_rate, None, None).reasons)
    said_zero = no_data_answer(answer="The late rate is 0% (n = 0).")
    assert not score_item(spec, said_zero, None, None).passed
    no_rows = no_data_answer(rows=[], row_count=0, answer="No orders match.")
    assert not score_item(spec, no_rows, None, None).passed


def test_a_zero_count_matches_a_zero_cell() -> None:
    spec = {**ITEMS[0], "expect": {"status": ["answered"],
            "values": [{"column": "canceled", "kind": "count"}]}}  # fmt: skip
    got = answer(columns=[{"name": "canceled"}], rows=[[0]], row_count=1)
    assert score_item(spec, got, None, {"rows": [{"canceled": 0}]}).passed
    empty = answer(rows=[], row_count=0)
    assert not score_item(spec, empty, None, {"rows": [{"canceled": 0}]}).passed
