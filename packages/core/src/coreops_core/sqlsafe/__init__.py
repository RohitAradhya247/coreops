"""Checked, read-only SQL for the chatbot and (Phase 5) the agents: check, run, explain."""

from coreops_core.sqlsafe.checker import (
    FETCH_LIMIT,
    ROW_LIMIT,
    CheckedQuery,
    SqlRejectedError,
    check_sql,
)
from coreops_core.sqlsafe.executor import QueryFailedError, QueryResult, run_checked
from coreops_core.sqlsafe.notes import RuleNote, Rules, filters_applied, rule_notes

__all__ = [
    "FETCH_LIMIT",
    "ROW_LIMIT",
    "CheckedQuery",
    "QueryFailedError",
    "QueryResult",
    "RuleNote",
    "Rules",
    "SqlRejectedError",
    "check_sql",
    "filters_applied",
    "rule_notes",
    "run_checked",
]
