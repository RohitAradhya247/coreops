"""Query results: as JSON for the UI, as a text table for the answer model, column kinds."""

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from coreops_api.chat.schemas import ColumnKind, ResultColumn
from coreops_core.chat_access import VIEWS
from coreops_core.sqlsafe import QueryResult
from coreops_core.sqlsafe.checker import COUNT_NAME, RATE_NAME

ROWS_FOR_MODEL = 50
TEXT_CELL_LIMIT = 500
MONEY_NAME = re.compile(r".*(gmv|brl|freight|price|aov|revenue|payment).*")
COUNT_COLUMNS = {c.name for v in VIEWS for c in v.columns if c.count}

Cell = str | int | float | bool | None


def json_cell(value: Any) -> Cell:
    """Money and other decimals stay exact strings; dates are ISO strings."""
    if value is None or isinstance(value, bool | int | float | str):
        return value
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, datetime | date):
        return value.isoformat()
    return str(value)


def json_rows(result: QueryResult) -> list[list[Cell]]:
    return [[json_cell(v) for v in row] for row in result.rows]


def column_kind(name: str, values: list[Any]) -> ColumnKind:
    lowered = name.lower()
    present = [v for v in values if v is not None]
    if present and all(isinstance(v, datetime | date) for v in present):
        return "date"
    if present and all(isinstance(v, str) for v in present):
        return "text"
    if MONEY_NAME.match(lowered):
        return "money"
    if RATE_NAME.match(lowered):
        return "rate"
    if lowered in COUNT_COLUMNS or COUNT_NAME.match(lowered):
        return "count"
    return "number"


def columns(result: QueryResult) -> list[ResultColumn]:
    return [
        ResultColumn(name=name, kind=column_kind(name, [row[i] for row in result.rows]))
        for i, name in enumerate(result.columns)
    ]


def model_cell(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, Decimal):
        return format(round(value, 6).normalize(), "f")
    text = str(value).replace("\t", " ").replace("\n", " ")
    return text[:TEXT_CELL_LIMIT] + ("..." if len(text) > TEXT_CELL_LIMIT else "")


def model_table(result: QueryResult) -> str:
    """The first ROWS_FOR_MODEL rows as tab-separated text, with a header line."""
    lines = ["\t".join(result.columns)]
    lines += ["\t".join(model_cell(v) for v in row) for row in result.rows[:ROWS_FOR_MODEL]]
    shown = min(len(result.rows), ROWS_FOR_MODEL)
    more = len(result.rows) > shown or result.truncated
    lines.append(f"({shown} rows shown{'; more rows exist' if more else ''})")
    return "\n".join(lines)
