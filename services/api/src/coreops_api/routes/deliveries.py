"""Delivery records and the delivery summary.

Records may include immature orders (support needs recent ones) but default to mature only.
The summary ALWAYS counts mature orders only; there is no parameter to change that.
"""

from enum import StrEnum
from typing import Annotated, Any, ClassVar

from fastapi import APIRouter, Depends, Query
from pydantic import Field
from sqlalchemy import ColumnElement, Date, Integer, cast, func, select

from coreops_api.auth.deps import require
from coreops_api.auth.permissions import Permission
from coreops_api.db import ReadEngine, read_only
from coreops_api.marts.params import DateRangeQuery, PageQuery, StateCode, StrictQuery
from coreops_api.marts.query import (
    Listing,
    Paged,
    date_filters,
    equals_filters,
    fetch_capped,
    fetch_page,
    group_label,
    order_by,
)
from coreops_api.marts.schemas import DeliveryRecord, DeliverySummary
from coreops_api.marts.scope import (
    Maturity,
    Scope,
    Window,
    mature_only,
    maturity_clause,
    outcome_range,
    read_meta,
    window_clause,
)
from coreops_api.marts.tables import fct_deliveries
from coreops_api.routes.common import ERRORS

router = APIRouter(prefix="/v1/deliveries", tags=["deliveries"], responses=ERRORS)
t = fct_deliveries


class DeliveriesQuery(PageQuery, DateRangeQuery):
    SORTABLE: ClassVar[tuple[str, ...]] = ("purchase_date", "delivery_days", "days_vs_estimate")
    DEFAULT_SORT: ClassVar[str] = "-purchase_date"

    maturity: Maturity = Field(
        default=Maturity.MATURE,
        description="Default mature. Ask for not_mature/all explicitly to see recent orders.",
    )
    window: Window = Field(default=Window.CORE, description="Purchase window; default core.")
    seller_state: StateCode | None = None
    customer_state: StateCode | None = None
    route: str | None = Field(default=None, pattern=r"^[A-Z]{2}>[A-Z]{2}$", examples=["SP>RJ"])
    is_late: bool | None = None
    has_date_anomaly: bool | None = None


@router.get(
    "",
    summary="Delivery records (default: mature core orders)",
    dependencies=[Depends(require(Permission.ORDERS_READ))],
)
def list_deliveries(
    engine: ReadEngine, q: Annotated[DeliveriesQuery, Query()]
) -> Paged[DeliveryRecord]:
    with read_only(engine) as conn:
        stmt = select(t).where(
            window_clause(t, q.window),
            maturity_clause(t, q.maturity),
            *date_filters(t.c.purchase_date, q),
            *equals_filters(
                t,
                {
                    "seller_state": q.seller_state,
                    "customer_state": q.customer_state,
                    "route": q.route,
                },
            ),
        )
        for flag in ("is_late", "has_date_anomaly"):
            value = getattr(q, flag)
            if value is not None:
                stmt = stmt.where(t.c[flag].is_(value))
        ordered = stmt.order_by(*order_by(t, q, ["order_id"]))
        data, page = fetch_page(conn, ordered, q, DeliveryRecord)
        scope = Scope.from_meta(read_meta(conn), window=q.window, maturity=q.maturity)
        return Paged(data=data, page=page, scope=scope)


class DeliveryGroup(StrEnum):
    NONE = "none"
    CUSTOMER_STATE = "customer_state"
    SELLER_STATE = "seller_state"
    ROUTE = "route"
    MONTH = "month"


def _group_column(group_by: DeliveryGroup) -> ColumnElement[Any] | None:
    return {
        DeliveryGroup.NONE: None,
        DeliveryGroup.CUSTOMER_STATE: t.c.customer_state,
        DeliveryGroup.SELLER_STATE: t.c.seller_state,
        DeliveryGroup.ROUTE: t.c.route,
        DeliveryGroup.MONTH: cast(func.date_trunc("month", t.c.purchase_date), Date),
    }[group_by]


class DeliverySummaryQuery(DateRangeQuery, StrictQuery):
    customer_state: StateCode | None = None
    seller_state: StateCode | None = None
    group_by: DeliveryGroup = DeliveryGroup.NONE


DELIVERY_METRICS = (
    func.count().label("orders"),
    func.count(t.c.delivered_to_customer_at).label("delivered_orders"),
    func.count().filter(t.c.is_late.is_(True)).label("late_orders"),
    func.avg(cast(t.c.is_late, Integer)).label("late_rate"),
    func.avg(t.c.delivery_days).label("avg_delivery_days"),
    func.percentile_cont(0.5).within_group(t.c.delivery_days).label("p50_delivery_days"),
    func.percentile_cont(0.9).within_group(t.c.delivery_days).label("p90_delivery_days"),
    func.avg(t.c.days_vs_estimate).label("avg_days_vs_estimate"),
)


@router.get(
    "/summary",
    summary="Late rate and delivery days over MATURE orders only",
    dependencies=[Depends(require(Permission.SUMMARY_READ))],
)
def delivery_summary(
    engine: ReadEngine, q: Annotated[DeliverySummaryQuery, Query()]
) -> Listing[DeliverySummary]:
    """A range that runs past the maturity cut is clipped (see `scope.effective_date_*`). A
    range with no mature orders gives null metrics and n = 0, never 0."""
    with read_only(engine) as conn:
        meta = read_meta(conn)
        start, end = outcome_range(meta, q.date_from, q.date_to)
        group = _group_column(q.group_by)
        columns = (
            [*DELIVERY_METRICS] if group is None else [group.label("group"), *DELIVERY_METRICS]
        )
        stmt = select(*columns).where(
            mature_only(t),
            t.c.purchase_date.between(start, end),
            *equals_filters(
                t, {"customer_state": q.customer_state, "seller_state": q.seller_state}
            ),
        )
        if group is not None:
            stmt = stmt.group_by(group).order_by(group)
        rows = fetch_capped(conn, stmt)
        data = [
            DeliverySummary.model_validate(
                {**row._mapping, "group": group_label(row._mapping.get("group"))}
            )
            for row in rows
        ]
        scope = Scope.from_meta(
            meta, window=Window.CORE, maturity=Maturity.MATURE, effective=(start, end)
        )
        return Listing(data=data, scope=scope)
