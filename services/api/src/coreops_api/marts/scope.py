"""The window and maturity rules, in one place (approved 2026-11-13, see docs/plans/phase-2.md).

- GMV and order counts use the core window; rows outside it are kept for reconciliation.
- Delivery and review metrics use mature orders only (is_outcome_mature).

The API never recomputes a flag from dates: every clause here filters on the mart's own flag
columns, and the as-of date, N and the maturity cut come from marts.meta_as_of.
"""

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement, Connection, Table, select, true

from coreops_api.marts.tables import meta_as_of


class Window(StrEnum):
    CORE = "core"
    LAUNCH_2016 = "launch_2016"
    CENSORED_TAIL_2018 = "censored_tail_2018"
    ALL = "all"


class Maturity(StrEnum):
    MATURE = "mature"
    NOT_MATURE = "not_mature"
    ALL = "all"


def window_clause(table: Table, window: Window) -> ColumnElement[bool]:
    if window is Window.ALL:
        return true()
    return table.c.window_period == window.value


def maturity_clause(table: Table, maturity: Maturity) -> ColumnElement[bool]:
    if maturity is Maturity.ALL:
        return true()
    return table.c.is_outcome_mature.is_(maturity is Maturity.MATURE)


def mature_only(table: Table) -> ColumnElement[bool]:
    """The fixed filter for every delivery and review metric. Not a parameter on purpose."""
    return table.c.is_outcome_mature.is_(True)


class MetaAsOf(BaseModel):
    """marts.meta_as_of: the rules in force and the counts they imply."""

    as_of_date: date
    core_window_start: date
    core_window_end: date
    outcome_maturity_days: int
    maturity_reference_start: date
    maturity_reference_end_exclusive: date
    maturity_basis: str
    outcome_mature_through: date
    orders_total: int
    orders_launch_2016: int
    orders_core: int
    orders_censored_tail_2018: int
    core_orders_mature: int
    core_orders_not_mature: int
    rule_approved_on: date
    rule_summary: str


def read_meta(conn: Connection) -> MetaAsOf:
    row = conn.execute(select(meta_as_of)).one()
    return MetaAsOf.model_validate(dict(row._mapping))


class Scope(BaseModel):
    """Which rule a response applied. Present on every /v1 data response."""

    as_of_date: date
    outcome_maturity_days: int
    outcome_mature_through: date = Field(
        description="Last purchase date whose delivery and review outcomes count."
    )
    window: Window | None = Field(default=None, description="Window filter applied, if any.")
    maturity: Maturity | None = Field(default=None, description="Maturity filter applied, if any.")
    effective_date_from: date | None = Field(
        default=None, description="For metrics: the purchase-date range actually counted."
    )
    effective_date_to: date | None = None

    @classmethod
    def from_meta(
        cls,
        meta: MetaAsOf,
        window: Window | None = None,
        maturity: Maturity | None = None,
        effective: tuple[date, date] | None = None,
    ) -> "Scope":
        return cls(
            as_of_date=meta.as_of_date,
            outcome_maturity_days=meta.outcome_maturity_days,
            outcome_mature_through=meta.outcome_mature_through,
            window=window,
            maturity=maturity,
            effective_date_from=effective[0] if effective else None,
            effective_date_to=effective[1] if effective else None,
        )


def outcome_range(
    meta: MetaAsOf, date_from: date | None, date_to: date | None
) -> tuple[date, date]:
    """The purchase dates an outcome metric may count: the request's range, clipped to the
    mature part of the core window. May come back empty (from > to): the metric is then null."""
    start = max(date_from, meta.core_window_start) if date_from else meta.core_window_start
    end = min(date_to, meta.outcome_mature_through) if date_to else meta.outcome_mature_through
    return start, end
