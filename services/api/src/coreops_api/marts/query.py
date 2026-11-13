"""Small helpers that turn validated params into SQLAlchemy Core and rows into models."""

from collections.abc import Sequence
from datetime import date
from typing import Any

from pydantic import BaseModel
from sqlalchemy import ColumnElement, Connection, Select, Table, func, select

from coreops_api.errors import ApiError
from coreops_api.marts.params import DateRangeQuery, PageQuery
from coreops_api.marts.scope import Scope


class PageInfo(BaseModel):
    limit: int
    offset: int
    total: int


class Paged[ModelT: BaseModel](BaseModel):
    """The list envelope: rows, paging, and the rule applied."""

    data: list[ModelT]
    page: PageInfo
    scope: Scope


class Listing[ModelT: BaseModel](BaseModel):
    """An unpaged result (summaries, time series): rows and the rule applied."""

    data: list[ModelT]
    scope: Scope


def order_by(table: Table, params: PageQuery, tiebreak: Sequence[str]) -> list[ColumnElement[Any]]:
    """The requested sort, NULLs last, then the primary key so pages are stable."""
    field, descending = params.sort_key
    column = table.c[field]
    first = column.desc().nulls_last() if descending else column.asc().nulls_last()
    return [first, *(table.c[name].asc() for name in tiebreak if name != field)]


def fetch_page[ModelT: BaseModel](
    conn: Connection,
    stmt: Select[Any],
    params: PageQuery,
    model: type[ModelT],
) -> tuple[list[ModelT], PageInfo]:
    """Run `stmt` (already filtered and ordered) for one page, plus the total row count."""
    total = conn.execute(
        select(func.count()).select_from(stmt.order_by(None).subquery())
    ).scalar_one()
    rows = conn.execute(stmt.limit(params.limit).offset(params.offset)).all()
    data = [model.model_validate(dict(row._mapping)) for row in rows]
    return data, PageInfo(limit=params.limit, offset=params.offset, total=int(total))


def to_models[ModelT: BaseModel](rows: Sequence[Any], model: type[ModelT]) -> list[ModelT]:
    return [model.model_validate(dict(row._mapping)) for row in rows]


def date_filters(column: ColumnElement[Any], q: DateRangeQuery) -> list[ColumnElement[bool]]:
    """date_from <= column <= date_to, for whichever bounds were given."""
    clauses: list[ColumnElement[bool]] = []
    if q.date_from:
        clauses.append(column >= q.date_from)
    if q.date_to:
        clauses.append(column <= q.date_to)
    return clauses


def equals_filters(table: Table, pairs: dict[str, object]) -> list[ColumnElement[bool]]:
    """column == value for every pair whose value was given."""
    return [table.c[name] == value for name, value in pairs.items() if value is not None]


def group_label(value: object) -> str | None:
    """A summary's group value as text (dates as ISO dates)."""
    if value is None:
        return None
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


# Unpaged results (sales series and groupings, summaries) are capped. Measured on the real data
# (docs/phase-reports/phase-2.md), only sales by category x month goes over: 1,282 rows unfiltered.
# A partial page of a chart's data would silently give wrong totals, so over the cap the request
# is refused with a 422 that asks for a narrower filter, instead of being paged.
MAX_UNPAGED_ROWS = 1000


def fetch_capped(conn: Connection, stmt: Select[Any]) -> Sequence[Any]:
    """All rows of `stmt`, or a 422 `too_many_rows` if there are more than MAX_UNPAGED_ROWS."""
    count = conn.execute(
        select(func.count()).select_from(stmt.order_by(None).subquery())
    ).scalar_one()
    if count > MAX_UNPAGED_ROWS:
        raise ApiError(
            422,
            "too_many_rows",
            f"This query returns {count:,} rows; the limit is {MAX_UNPAGED_ROWS:,}. "
            "Narrow it with date_from/date_to, a category or a state.",
        )
    return conn.execute(stmt).all()
