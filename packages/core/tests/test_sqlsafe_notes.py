"""Rule notes and filters, read from the checked SQL by code (plan sections 3 and 8)."""

from datetime import date

from coreops_core.chat_access import Scope
from coreops_core.sqlsafe import Rules, check_sql, filters_applied, rule_notes

RULES = Rules(
    as_of_date=date(2018, 8, 19),
    core_window_start=date(2017, 1, 1),
    outcome_maturity_days=49,
    outcome_mature_through=date(2018, 7, 1),
)


def codes(sql: str, scope: Scope = Scope.ANALYST) -> list[str]:
    return [n.code for n in rule_notes(check_sql(sql, scope), RULES)]


def test_sales_views_say_core_window_and_outcome_views_say_mature_only() -> None:
    assert codes("select sum(gmv_brl) as gmv from daily_sales") == ["core_window"]
    assert codes("select count(*) as n from delivery_outcomes") == ["mature_only"]
    both = "select count(*) as n from orders o join delivery_outcomes d using (order_id)"
    assert codes(both) == ["core_window", "mature_only"]


def test_note_text_uses_the_rules_dates() -> None:
    [note] = rule_notes(
        check_sql("select count(*) as n from review_outcomes", Scope.ANALYST), RULES
    )
    assert note.text == "Mature orders only: placed up to 1 Jul 2018 (49-day maturity)."


def test_an_outcome_range_past_the_maturity_cut_is_flagged_as_clipped() -> None:
    sql = (
        "select count(is_late) as n, avg(is_late::int) as late_rate from delivery_outcomes "
        "where purchase_date between '2018-06-01' and '2018-08-31'"
    )
    assert "clipped_maturity" in codes(sql)
    flipped = "select count(*) as n from delivery_outcomes where '2018-08-01' >= purchase_date"
    assert "clipped_maturity" in codes(flipped)
    inside = "select count(*) as n from delivery_outcomes where purchase_date < '2018-06-01'"
    assert "clipped_maturity" not in codes(inside)


def test_a_sales_range_outside_the_core_window_is_flagged() -> None:
    sql = "select sum(gmv_brl) as gmv from daily_sales where date_day >= '2016-09-01'"
    assert "clipped_core_start" in codes(sql)
    late = "select sum(gmv_brl) as gmv from daily_sales where date_day <= '2018-12-31'"
    assert "clipped_core_end" in codes(late)


def test_filters_are_described_in_plain_words() -> None:
    query = check_sql(
        "select count(*) as n from orders where customer_state = 'SP' "
        "and purchase_date between '2018-01-01' and '2018-06-30' "
        "and order_status in ('delivered', 'shipped')",
        Scope.ANALYST,
    )
    assert filters_applied(query) == [
        "Customer state: SP",
        "Purchased: 1 Jan 2018 to 30 Jun 2018",
        "Order status: delivered, shipped",
    ]


def test_an_unknown_predicate_is_shown_as_sql() -> None:
    query = check_sql("select count(*) as n from delivery_outcomes where is_late", Scope.ANALYST)
    assert filters_applied(query) == ["delivery_outcomes.is_late"]
