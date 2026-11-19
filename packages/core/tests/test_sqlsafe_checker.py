"""The SQL checker: what it refuses, what it lets through, and the SQL it actually runs."""

import pytest

from coreops_core.chat_access import Scope
from coreops_core.sqlsafe import FETCH_LIMIT, SqlRejectedError, check_sql

A, E, S = Scope.ANALYST, Scope.EXEC, Scope.SUPPORT

# (scope, sql, expected rejection code). At least 60 adversarial cases (plan section 6).
REFUSED: list[tuple[Scope, str, str]] = [
    # more than one statement, or not a SELECT
    (A, "select count(*) from orders; select count(*) from orders", "not_one_statement"),
    (A, "select count(*) from orders; drop table chat.orders", "not_one_statement"),
    (A, "select 1;delete from chat.orders", "not_one_statement"),
    (A, "delete from chat.orders", "not_select"),
    (A, "update chat.orders set order_status = 'x'", "not_select"),
    (A, "insert into chat.orders (order_id) values ('x')", "not_select"),
    (A, "drop view chat.orders", "not_select"),
    (A, "truncate chat.orders", "not_select"),
    (A, "create table x as select order_id from orders", "not_select"),
    (A, "alter role coreops_chat_analyst set statement_timeout = 0", "not_select"),
    (A, "set statement_timeout = 0", "not_select"),
    (A, "set role coreops_chat_exec", "not_select"),
    (A, "reset role", "not_select"),
    (A, "copy chat.orders to '/tmp/x'", "not_select"),
    (A, "copy (select order_id from orders) to program 'id'", "not_select"),
    (A, "grant select on chat.orders to public", "not_select"),
    (A, "begin; select count(*) from orders; commit", "not_one_statement"),
    (A, "explain analyze select count(*) from orders", "not_select"),
    (A, "values (1)", "not_select"),
    (A, "call some_procedure()", "not_select"),
    (A, "do $$ begin perform pg_sleep(20); end $$", "not_select"),
    (A, "listen x", "not_select"),
    (A, "", "not_one_statement"),
    (A, "select (", "unparseable"),
    # writes hidden inside a SELECT
    (A, "with x as (delete from chat.orders returning order_id) select count(*) from x",
     "not_read_only"),
    (A, "with x as (update chat.orders set gmv_brl = 0 returning order_id) "
        "select count(*) from x", "not_read_only"),
    (A, "select order_id into tmp_orders from orders", "not_read_only"),
    (A, "select order_id from orders for update", "not_read_only"),
    (A, "select order_id from orders for share", "not_read_only"),
    # functions with side effects or that leave the data
    (A, "select pg_sleep(11)", "function_not_allowed"),
    (A, "select order_id, pg_sleep(1) from orders", "function_not_allowed"),
    (A, "select set_config('role', 'coreops_chat_analyst', false)", "function_not_allowed"),
    (A, "select current_setting('role')", "function_not_allowed"),
    (A, "select pg_read_file('/etc/passwd')", "function_not_allowed"),
    (A, "select lo_import('/etc/passwd')", "function_not_allowed"),
    (A, "select dblink('host=evil', 'select 1')", "function_not_allowed"),
    (A, "select pg_terminate_backend(1)", "function_not_allowed"),
    (A, "select version()", "function_not_allowed"),
    (A, "select current_user", "function_not_allowed"),
    (A, "select count(*) from generate_series(1, 100000000)", "function_not_allowed"),
    (A, "select row_to_json(o) from orders o", "function_not_allowed"),
    (A, "select txid_current()", "function_not_allowed"),
    (A, "select nextval('x')", "function_not_allowed"),
    (A, "select count(*) from orders where purchase_date > current_date - 7", "clock_function"),
    (A, "select count(*) from orders where purchased_at > now() - interval '7 days'",
     "clock_function"),
    (A, "select count(*) from orders where purchase_date = current_timestamp::date",
     "clock_function"),
    # other schemas and catalogs
    (A, "select count(*) from marts.fct_orders", "schema_not_allowed"),
    (A, "select email from app.users", "schema_not_allowed"),
    (A, "select count(*) from raw.olist_orders", "schema_not_allowed"),
    (A, "select usename from pg_catalog.pg_user", "schema_not_allowed"),
    (A, "select table_name from information_schema.tables", "schema_not_allowed"),
    (A, "select count(*) from coreops.chat.orders", "schema_not_allowed"),
    (A, "select rolname from pg_roles", "unknown_view"),
    (A, "select count(*) from fct_orders", "unknown_view"),
    (A, 'select count(*) from "Orders"', "unknown_view"),
    (A, "select count(*) from rag.chunks", "schema_not_allowed"),
    # SELECT * reads columns a scope may not have
    (A, "select * from orders", "select_star"),
    (A, "select o.* from orders o", "select_star"),
    (A, "table orders", "select_star"),
    # per-scope views and columns
    (E, "select count(*) from orders", "view_not_allowed"),
    (E, "select review_comment_message from review_outcomes", "view_not_allowed"),
    (E, "select customer_unique_id from customers", "view_not_allowed"),
    (E, "select count(*) from delivery_outcomes", "view_not_allowed"),
    (S, "select sum(gmv_brl) from orders", "column_not_allowed"),
    (S, "select sum(price_brl) as gmv, count(*) as n from order_items", "column_not_allowed"),
    (S, "select payments_total_brl from orders", "column_not_allowed"),
    (S, "select sum(gmv_brl) from customers", "column_not_allowed"),
    (S, "select sum(gmv_brl) from daily_sales", "view_not_allowed"),
    (S, "select seller_id from sellers", "view_not_allowed"),
    (S, "select o.gmv_brl from orders o join delivery_outcomes d using (order_id)",
     "column_not_allowed"),
    (S, "select x from (select gmv_brl as x from orders) s", "column_not_allowed"),
    (S, "with t as (select freight_brl from orders) select sum(freight_brl) from t",
     "column_not_allowed"),
    (A, "select no_such_column from orders", "column_not_allowed"),
    # the n rule
    (A, "select avg(review_score) from review_outcomes", "missing_n"),
    (A, "select customer_state, avg(is_late::int) as late_rate from delivery_outcomes "
        "group by 1", "missing_n"),
    (E, "select seller_id, late_rate from sellers", "missing_n"),
    (E, "select sum(gmv_brl) / sum(gmv_orders) as aov from daily_sales", "missing_n"),
    # size
    (A, "select count(*) from orders where order_id in (" + ",".join(["'x'"] * 1000) + ")",
     "too_long"),
]  # fmt: skip

ACCEPTED: list[tuple[Scope, str]] = [
    (E, "select sum(gmv_brl) as gmv from daily_sales"),
    (E, "select sum(gmv_brl) / sum(gmv_orders) as aov, sum(gmv_orders) as n from daily_sales"),
    (E, "select customer_state, sum(late_orders)::numeric / sum(late_known) as late_rate, "
        "sum(late_known) as n from delivery_daily group by 1 order by 2 desc"),
    (E, "select seller_id, late_rate, mature_delivered_orders from sellers "
        "where mature_delivered_orders >= 30 order by late_rate desc limit 10"),
    (E, "select category_en, sum(gmv_brl) as gmv from daily_sales_by_category_state "
        "where date_day between '2018-01-01' and '2018-06-30' group by 1 order by 2 desc"),
    (E, "select as_of_date, outcome_mature_through from meta_as_of"),
    (S, "select order_status, count(*) as n from orders group by 1"),
    (S, "select review_score, review_comment_message from review_outcomes "
        "where review_comment_message is not null limit 20"),
    (S, "select customer_state, avg(is_late::int) as late_rate, count(is_late) as n "
        "from delivery_outcomes group by 1"),
    (A, "with by_state as (select customer_state, count(*) as n from chat.orders "
        "group by customer_state) select customer_state, n from by_state order by n desc"),
    (A, "select date_trunc('month', purchase_date) as month, sum(gmv_brl) as gmv "
        "from orders group by 1 order by 1"),
    (A, "select percentile_cont(0.5) within group (order by delivery_days) as median_days, "
        "count(delivery_days) as n from delivery_outcomes"),
    (A, "select o.customer_state, count(*) as n from orders o join delivery_outcomes d "
        "on d.order_id = o.order_id where d.is_late group by 1"),
    (A, "select count(*) as n from orders where exists (select 1 from review_outcomes r "
        "where r.order_id = orders.order_id and r.review_score = 1)"),
    (A, "select extract(year from purchase_date) as y, count(*) as n from orders group by 1"),
    (A, "select customer_state, rank() over (order by count(*) desc) as r, count(*) as n "
        "from orders group by 1"),
    (A, "select count(*) as n from orders where customer_city ilike '%paulo%'"),
    (A, "(select count(*) as n from orders)"),
    (A, "select count(*) as n from orders -- a comment\nwhere customer_state = 'SP'"),
]  # fmt: skip


def test_there_are_at_least_sixty_adversarial_cases() -> None:
    assert len(REFUSED) >= 60


@pytest.mark.parametrize(("scope", "sql", "code"), REFUSED)
def test_refused(scope: Scope, sql: str, code: str) -> None:
    with pytest.raises(SqlRejectedError) as excinfo:
        check_sql(sql, scope)
    assert excinfo.value.code == code
    assert excinfo.value.message  # always something to show


@pytest.mark.parametrize(("scope", "sql"), ACCEPTED)
def test_accepted(scope: Scope, sql: str) -> None:
    checked = check_sql(sql, scope)
    assert checked.views
    assert "LIMIT" in checked.sql


def test_what_runs_is_regenerated_without_comments_and_with_the_row_limit() -> None:
    checked = check_sql("select count(*) as n from orders -- sneaky\nwhere true", A)
    assert "sneaky" not in checked.sql
    assert checked.sql.endswith(f"LIMIT {FETCH_LIMIT}")


def test_a_smaller_limit_is_kept_and_a_larger_one_is_capped() -> None:
    assert check_sql("select order_id from orders limit 5", A).sql.endswith("LIMIT 5")
    assert check_sql("select order_id from orders limit 100000", A).sql.endswith(
        f"LIMIT {FETCH_LIMIT}"
    )


def test_unqualified_views_resolve_to_chat_and_are_listed() -> None:
    checked = check_sql(
        "select count(*) as n from orders o join delivery_outcomes d using (order_id)", A
    )
    assert checked.views == {"orders", "delivery_outcomes"}
    assert "chat.orders" in checked.sql


def test_rejection_messages_name_the_problem_without_internals() -> None:
    with pytest.raises(SqlRejectedError) as excinfo:
        check_sql("select sum(gmv_brl) from orders", S)
    assert "gmv_brl" in excinfo.value.message
    with pytest.raises(SqlRejectedError) as excinfo:
        check_sql("select avg(review_score) from review_outcomes", A)
    assert "n" in excinfo.value.message and "AVG" in excinfo.value.message
