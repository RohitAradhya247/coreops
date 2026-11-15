"""Tests for the access check: verdict logic and probe coverage. The DB run is in CI."""

import pytest

from coreops_core.chat_access import VIEWS, Scope, visible_columns
from coreops_core.testing import TEST_ROLE_NAMES
from coreops_pipelines.access_check import APP_PROBES, Probe, ProbeResult, chat_probes


def test_verdict_compares_outcome_with_expectation() -> None:
    allowed = Probe("read", "SELECT 1", should_succeed=True)
    refused = Probe("write", "INSERT ...", should_succeed=False)
    assert ProbeResult(allowed, succeeded=True, detail="ok").as_expected
    assert not ProbeResult(allowed, succeeded=False, detail="denied").as_expected
    assert ProbeResult(refused, succeeded=False, detail="denied").as_expected
    assert not ProbeResult(refused, succeeded=True, detail="ok").as_expected


@pytest.mark.parametrize("scope", list(Scope))
def test_chat_probes_try_every_column_of_every_view(scope: Scope) -> None:
    probes = {p.statement: p.should_succeed for p in chat_probes(scope, TEST_ROLE_NAMES)}
    for view in VIEWS:
        granted = {c.name for c in visible_columns(view, scope)}
        for column in view.columns:
            statement = f"SELECT count({column.name}) FROM chat.{view.name}"
            assert probes[statement] is (column.name in granted), statement


@pytest.mark.parametrize("scope", list(Scope))
def test_chat_probes_refuse_other_schemas_writes_and_role_switches(scope: Scope) -> None:
    refused = " ".join(
        p.statement for p in chat_probes(scope, TEST_ROLE_NAMES) if not p.should_succeed
    )
    for fragment in (
        "marts.",
        "app.users",
        "raw.",
        "staging.",
        "INSERT INTO chat.",
        "CREATE TABLE",
        "CREATE TEMP TABLE",
        "SET ROLE",
        "set_config('role'",
        "pg_sleep(11)",
    ):
        assert fragment in refused, fragment


def test_support_is_refused_every_money_column_and_exec_every_row_view() -> None:
    support = {p.statement: p.should_succeed for p in chat_probes(Scope.SUPPORT, TEST_ROLE_NAMES)}
    exec_ = {p.statement: p.should_succeed for p in chat_probes(Scope.EXEC, TEST_ROLE_NAMES)}
    for view in VIEWS:
        for column in view.columns:
            statement = f"SELECT count({column.name}) FROM chat.{view.name}"
            if column.money:
                assert support[statement] is False, statement
            if view.name in (
                "orders",
                "order_items",
                "delivery_outcomes",
                "review_outcomes",
                "customers",
            ):
                assert exec_[statement] is False, statement


def test_app_probes_cover_the_audit_log_and_no_ddl() -> None:
    refused_sql = " ".join(p.statement for p in APP_PROBES if not p.should_succeed)
    allowed_sql = " ".join(p.statement for p in APP_PROBES if p.should_succeed)
    assert "INSERT INTO app.audit_log" in allowed_sql
    for statement in ("UPDATE app.audit_log", "DELETE FROM app.audit_log", "CREATE TABLE app."):
        assert statement in refused_sql
    assert "raw." in refused_sql and "INSERT INTO marts." in refused_sql
