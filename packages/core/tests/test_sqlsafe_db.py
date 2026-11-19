"""Run checked SQL as the real chat logins of a test database (TEST_DATABASE_URL).

The chat views here are synthetic (catalog columns over generate_series), owned by the dbt test
role, with the column grants applied, exactly as dbt and setup leave a real database.
"""

from collections.abc import Callable

import psycopg
import pytest

from coreops_core.chat_access import Scope
from coreops_core.db_roles import apply, apply_chat_grants
from coreops_core.sqlsafe import (
    ROW_LIMIT,
    CheckedQuery,
    QueryFailedError,
    check_sql,
    run_checked,
)
from coreops_core.testing import (
    TEST_ROLE_NAMES,
    TEST_ROLE_PASSWORDS,
    PgServer,
    catalog_view_statements,
)

ROWS = ROW_LIMIT + 50


@pytest.fixture(scope="module")
def chat_db(pg_server: PgServer, fresh_database: Callable[[str], str]) -> tuple[PgServer, str]:
    name = fresh_database("sqlsafe_test")
    apply(pg_server.conninfo(dbname=name), name, TEST_ROLE_NAMES, TEST_ROLE_PASSWORDS)
    dbt = pg_server.conninfo(
        dbname=name, user=TEST_ROLE_NAMES.dbt, password=TEST_ROLE_PASSWORDS.dbt
    )
    with psycopg.connect(dbt, autocommit=True) as conn:
        for statement in catalog_view_statements(rows=ROWS):
            conn.execute(statement.encode())
    apply_chat_grants(dbt, TEST_ROLE_NAMES)
    return pg_server, name


def login(chat_db: tuple[PgServer, str], scope: Scope, options: str = "") -> str:
    server, name = chat_db
    role = TEST_ROLE_NAMES.chat_roles()[scope]
    password = getattr(TEST_ROLE_PASSWORDS, f"chat_{scope.value}")
    conninfo = server.conninfo(dbname=name, user=role, password=password)
    return f"{conninfo} options='{options}'" if options else conninfo


def test_a_checked_query_runs_and_is_cut_at_the_row_limit(chat_db: tuple[PgServer, str]) -> None:
    result = run_checked(
        login(chat_db, Scope.SUPPORT), check_sql("select order_id from orders", Scope.SUPPORT)
    )
    assert result.columns == ["order_id"]
    assert len(result.rows) == ROW_LIMIT
    assert result.truncated is True


def test_aggregates_come_back_with_their_names(chat_db: tuple[PgServer, str]) -> None:
    query = check_sql(
        "select sum(late_orders) as late, sum(late_known) as n from delivery_daily", Scope.EXEC
    )
    result = run_checked(login(chat_db, Scope.EXEC), query)
    assert result.columns == ["late", "n"]
    assert result.truncated is False and len(result.rows) == 1


def test_sql_the_checker_missed_is_still_refused_by_the_database(
    chat_db: tuple[PgServer, str],
) -> None:
    """Simulate a checker gap: hand the executor SQL that was never checked for this scope."""
    passed_for_analyst = check_sql("select sum(gmv_brl) as gmv from orders", Scope.ANALYST)
    with pytest.raises(QueryFailedError) as excinfo:
        run_checked(login(chat_db, Scope.SUPPORT), passed_for_analyst)
    assert excinfo.value.code == "db_denied"
    unchecked = CheckedQuery(
        sql="SELECT count(*) FROM marts.fct_orders", views=frozenset(), tree=passed_for_analyst.tree
    )
    with pytest.raises(QueryFailedError) as excinfo:
        run_checked(login(chat_db, Scope.ANALYST), unchecked)
    assert excinfo.value.code == "db_denied"


def test_writes_fail_even_if_they_got_past_the_checker(chat_db: tuple[PgServer, str]) -> None:
    tree = check_sql("select count(*) as n from orders", Scope.ANALYST).tree
    write = CheckedQuery(sql="CREATE TABLE chat.x (n int)", views=frozenset(), tree=tree)
    with pytest.raises(QueryFailedError) as excinfo:
        run_checked(login(chat_db, Scope.ANALYST), write)
    assert excinfo.value.code in ("db_denied", "db_error")


def test_a_slow_query_hits_the_statement_timeout(chat_db: tuple[PgServer, str]) -> None:
    tree = check_sql("select count(*) as n from orders", Scope.ANALYST).tree
    slow = CheckedQuery(sql="SELECT pg_sleep(3)", views=frozenset(), tree=tree)
    # The real logins time out at 10 s; a 1 s session setting keeps this test fast.
    with pytest.raises(QueryFailedError) as excinfo:
        run_checked(login(chat_db, Scope.ANALYST, "-c statement_timeout=1000"), slow)
    assert excinfo.value.code == "timeout" and not excinfo.value.retryable


def test_a_database_error_is_retryable_and_shows_only_the_primary_message(
    chat_db: tuple[PgServer, str],
) -> None:
    query = check_sql(
        "select count(*) as n from orders where purchase_date = 'not a date'", Scope.ANALYST
    )
    with pytest.raises(QueryFailedError) as excinfo:
        run_checked(login(chat_db, Scope.ANALYST), query)
    assert excinfo.value.code == "db_error" and excinfo.value.retryable
    assert "invalid input syntax for type date" in excinfo.value.message
