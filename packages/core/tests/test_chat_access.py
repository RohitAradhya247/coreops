"""The chatbot's catalog: who may read what (docs/plans/phase-4.md, section 1)."""

from coreops_core.chat_access import (
    VIEWS,
    VIEWS_BY_NAME,
    Rule,
    Scope,
    allowed_columns,
    prompt_catalog,
    visible_columns,
)

ROW_VIEWS = {"orders", "order_items", "delivery_outcomes", "review_outcomes", "customers"}


def test_support_never_sees_a_money_column() -> None:
    for view in VIEWS:
        assert not any(c.money for c in visible_columns(view, Scope.SUPPORT)), view.name


def test_exec_sees_no_row_level_view_and_no_customer_text() -> None:
    visible = allowed_columns(Scope.EXEC)
    assert not ROW_VIEWS & visible.keys()
    for view in VIEWS:
        assert not any(c.untrusted_text for c in visible_columns(view, Scope.EXEC))


def test_support_sees_no_sales_aggregates_or_sellers() -> None:
    visible = allowed_columns(Scope.SUPPORT)
    for name in ("daily_sales", "daily_sales_by_category_state", "sellers"):
        assert name not in visible


def test_analyst_sees_everything() -> None:
    visible = allowed_columns(Scope.ANALYST)
    assert visible == {v.name: frozenset(c.name for c in v.columns) for v in VIEWS}


def test_every_stored_rate_names_a_count_column_of_its_view() -> None:
    for view in VIEWS:
        for column in view.columns:
            if column.n_column:
                assert view.column(column.n_column).count, (view.name, column.name)


def test_outcome_views_are_marked_and_sales_views_carry_no_outcome_columns() -> None:
    assert VIEWS_BY_NAME["delivery_outcomes"].rule is Rule.OUTCOME
    assert VIEWS_BY_NAME["review_daily"].rule is Rule.OUTCOME
    orders = {c.name for c in VIEWS_BY_NAME["orders"].columns}
    assert not orders & {"is_late", "delivery_days", "review_score", "delivered_to_customer_at"}


def test_prompt_catalog_lists_only_the_scope_s_columns() -> None:
    support = prompt_catalog(Scope.SUPPORT)
    assert "chat.orders" in support and "gmv_brl" not in support
    assert "chat.daily_sales " not in support
    exec_ = prompt_catalog(Scope.EXEC)
    assert "chat.orders " not in exec_ and "review_comment_message" not in exec_
    assert "chat.delivery_daily" in exec_
