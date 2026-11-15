"""The parity comparison itself (the live run is `make chat-parity`, also in CI's e2e job)."""

from datetime import date
from decimal import Decimal

from coreops_pipelines.chat_parity import CHECKS, compare, grouped, same

CHECK = CHECKS[1]  # delivery by customer state


def test_same_is_exact_for_money_and_relative_for_rates() -> None:
    assert same(Decimal("13312577.43"), "13312577.43")
    assert not same(Decimal("13312577.43"), "13312577.42")
    assert same(0.07071234567891, Decimal("0.0707123456789"))
    assert same(None, None) and not same(None, 0)


def test_compare_finds_a_changed_value_a_missing_group_and_a_count_mismatch() -> None:
    sql_rows = [{"grp": "SP", **dict.fromkeys(CHECK.fields, 1)},
                {"grp": "RJ", **dict.fromkeys(CHECK.fields, 1)}]  # fmt: skip
    api_rows = [{"group": "SP", **dict.fromkeys(CHECK.fields, 1), "late_rate": 0.5}]
    compared, differences = compare(CHECK, sql_rows, api_rows)
    assert compared == len(CHECK.fields)
    assert any("late_rate" in d for d in differences)
    assert any("'RJ' missing" in d for d in differences)
    assert any("2 groups" in d for d in differences)


def test_month_groups_compare_as_iso_dates() -> None:
    check = next(c for c in CHECKS if c.params == {"group_by": "month"})
    fields = dict.fromkeys(check.fields, 2)
    api = [{"group": "2018-01-01", **fields, "score_counts": {"1": 2, "5": 2}}]
    _, differences = compare(check, [{"grp": date(2018, 1, 1), **fields}], api)
    assert differences == []


def test_every_check_reads_chat_views_only() -> None:
    for check in CHECKS:
        assert "marts." not in check.sql and check.scope in ("exec", "support", "analyst")
    assert "GROUP BY 1" in grouped("SELECT {group} 1 FROM x {group_by}", "a")
