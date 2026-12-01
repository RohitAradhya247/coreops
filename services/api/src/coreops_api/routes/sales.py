"""Sales time series and sales by category and state. GMV rules as the marts define them; the
default window is core, and `scope.window` always says which window was used."""

from enum import StrEnum
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import Field
from sqlalchemy import ColumnElement, func, select

from coreops_api.auth.deps import require
from coreops_api.auth.permissions import Permission
from coreops_api.db import ReadEngine, read_only
from coreops_api.marts.params import Category, DateRangeQuery, StateCode, StrictQuery
from coreops_api.marts.query import (
    Listing,
    date_filters,
    equals_filters,
    fetch_capped,
    to_models,
)
from coreops_api.marts.schemas import CategoryStateSales, SalesPoint
from coreops_api.marts.scope import Scope, Window, read_meta, window_clause
from coreops_api.marts.tables import fct_daily_sales, fct_daily_sales_by_category_state
from coreops_api.routes.common import ERRORS

router = APIRouter(
    prefix="/v1/sales",
    tags=["sales"],
    responses=ERRORS,
    dependencies=[Depends(require(Permission.SALES_READ))],
)


class Grain(StrEnum):
    DAY = "day"
    WEEK = "week"
    MONTH = "month"


class DailySalesQuery(DateRangeQuery, StrictQuery):
    window: Window = Field(default=Window.CORE, description="Purchase window; default core.")
    grain: Grain = Grain.DAY


@router.get("/daily", summary="GMV, orders and AOV per day, week or month")
def daily_sales(engine: ReadEngine, q: Annotated[DailySalesQuery, Query()]) -> Listing[SalesPoint]:
    """Weeks and months sum the daily rows and recompute AOV as Σgmv / Σgmv_orders (never an
    average of daily averages). A week or month cut by the window or the range is partial."""
    with read_only(engine) as conn:
        t = fct_daily_sales
        period = {
            Grain.DAY: t.c.date_day,
            Grain.WEEK: t.c.week_start,
            Grain.MONTH: t.c.month_start,
        }[q.grain]
        gmv, gmv_orders = func.sum(t.c.gmv_brl), func.sum(t.c.gmv_orders)
        stmt = (
            select(
                period.label("period_start"),
                func.sum(t.c.orders).label("orders"),
                gmv_orders.label("gmv_orders"),
                func.sum(t.c["items"]).label("items"),
                gmv.label("gmv_brl"),
                func.sum(t.c.freight_brl).label("freight_brl"),
                func.round(gmv / func.nullif(gmv_orders, 0), 2).label("aov_brl"),
            )
            .where(window_clause(t, q.window), *date_filters(t.c.date_day, q))
            .group_by(period)
            .order_by(period)
        )
        data = to_models(fetch_capped(conn, stmt), SalesPoint)
        return Listing(data=data, scope=Scope.from_meta(read_meta(conn), window=q.window))


class CategoryStateGroup(StrEnum):
    CATEGORY = "category"
    CUSTOMER_STATE = "customer_state"
    MONTH = "month"
    CATEGORY_MONTH = "category_month"
    STATE_MONTH = "state_month"


class CategoryStateQuery(DateRangeQuery, StrictQuery):
    window: Window = Field(default=Window.CORE, description="Purchase window; default core.")
    category: Category | None = None
    customer_state: StateCode | None = None
    group_by: CategoryStateGroup = CategoryStateGroup.CATEGORY


@router.get(
    "/by-category-state",
    summary="Items, GMV and freight by category, state and/or month (no order count)",
)
def sales_by_category_state(
    engine: ReadEngine, q: Annotated[CategoryStateQuery, Query()]
) -> Listing[CategoryStateSales]:
    """No order count: an order with items in two categories would be counted twice.

    At most 1,000 rows (422 `too_many_rows` above that): category_month over the whole core
    window is 1,245 rows on the real data, so narrow it by date range, category or state."""
    with read_only(engine) as conn:
        t = fct_daily_sales_by_category_state
        month = func.date_trunc("month", t.c.date_day).cast(t.c.date_day.type)
        keys: dict[CategoryStateGroup, list[ColumnElement[Any]]] = {
            CategoryStateGroup.CATEGORY: [t.c.category_en],
            CategoryStateGroup.CUSTOMER_STATE: [t.c.customer_state],
            CategoryStateGroup.MONTH: [month.label("month_start")],
            CategoryStateGroup.CATEGORY_MONTH: [t.c.category_en, month.label("month_start")],
            CategoryStateGroup.STATE_MONTH: [t.c.customer_state, month.label("month_start")],
        }
        group = keys[q.group_by]
        gmv = func.sum(t.c.gmv_brl)
        stmt = (
            select(
                *group,
                func.sum(t.c["items"]).label("items"),
                gmv.label("gmv_brl"),
                func.sum(t.c.freight_brl).label("freight_brl"),
            )
            .where(
                window_clause(t, q.window),
                *date_filters(t.c.date_day, q),
                *equals_filters(t, {"category_en": q.category, "customer_state": q.customer_state}),
            )
            .group_by(*group)
        )
        by_month = q.group_by in (
            CategoryStateGroup.MONTH,
            CategoryStateGroup.CATEGORY_MONTH,
            CategoryStateGroup.STATE_MONTH,
        )
        stmt = stmt.order_by(*group) if by_month else stmt.order_by(gmv.desc(), *group)
        data = to_models(fetch_capped(conn, stmt), CategoryStateSales)
        return Listing(data=data, scope=Scope.from_meta(read_meta(conn), window=q.window))
