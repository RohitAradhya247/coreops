"""Order and order-item records."""

from typing import Annotated, ClassVar

from fastapi import APIRouter, Depends, Path, Query
from pydantic import Field
from sqlalchemy import select

from coreops_api.auth.deps import require
from coreops_api.auth.permissions import Permission
from coreops_api.db import ReadEngine, read_only
from coreops_api.errors import ApiError
from coreops_api.marts.params import (
    Category,
    DateRangeQuery,
    Hex32,
    OrderStatus,
    PageQuery,
    StateCode,
)
from coreops_api.marts.query import (
    Paged,
    date_filters,
    equals_filters,
    fetch_page,
    order_by,
    to_models,
)
from coreops_api.marts.schemas import OrderDetail, OrderItemRecord, OrderRecord
from coreops_api.marts.scope import Scope, Window, read_meta, window_clause
from coreops_api.marts.tables import fct_order_items, fct_orders
from coreops_api.routes.common import ERRORS, NOT_FOUND

router = APIRouter(prefix="/v1", tags=["orders"], responses=ERRORS)
can_read_orders = [Depends(require(Permission.ORDERS_READ))]


class OrdersQuery(PageQuery, DateRangeQuery):
    SORTABLE: ClassVar[tuple[str, ...]] = ("purchase_date", "gmv_brl")
    DEFAULT_SORT: ClassVar[str] = "-purchase_date"

    window: Window = Field(default=Window.CORE, description="Purchase window; default core.")
    customer_state: StateCode | None = None
    order_status: OrderStatus | None = None
    is_late: bool | None = None


@router.get("/orders", summary="Order records", dependencies=can_read_orders)
def list_orders(engine: ReadEngine, q: Annotated[OrdersQuery, Query()]) -> Paged[OrderRecord]:
    with read_only(engine) as conn:
        t = fct_orders
        stmt = select(t).where(
            window_clause(t, q.window),
            *date_filters(t.c.purchase_date, q),
            *equals_filters(
                t, {"customer_state": q.customer_state, "order_status": q.order_status}
            ),
        )
        if q.is_late is not None:
            stmt = stmt.where(t.c.is_late.is_(q.is_late))
        data, page = fetch_page(conn, stmt.order_by(*order_by(t, q, ["order_id"])), q, OrderRecord)
        return Paged(data=data, page=page, scope=Scope.from_meta(read_meta(conn), window=q.window))


@router.get(
    "/orders/{order_id}",
    summary="One order with its items (any window; the flags on the row say which)",
    dependencies=can_read_orders,
    responses=NOT_FOUND,
)
def get_order(engine: ReadEngine, order_id: Annotated[Hex32, Path()]) -> OrderDetail:
    with read_only(engine) as conn:
        row = conn.execute(
            select(fct_orders).where(fct_orders.c.order_id == order_id)
        ).one_or_none()
        if row is None:
            raise ApiError(404, "not_found", "No order with that id.")
        items = conn.execute(
            select(fct_order_items)
            .where(fct_order_items.c.order_id == order_id)
            .order_by(fct_order_items.c.order_item_id)
        ).all()
        return OrderDetail(**dict(row._mapping), items=to_models(items, OrderItemRecord))


class OrderItemsQuery(PageQuery, DateRangeQuery):
    SORTABLE: ClassVar[tuple[str, ...]] = ("purchase_date", "price_brl")
    DEFAULT_SORT: ClassVar[str] = "-purchase_date"

    window: Window = Field(default=Window.CORE, description="Purchase window; default core.")
    category: Category | None = Field(default=None, description="English category name.")
    seller_id: Hex32 | None = None
    seller_state: StateCode | None = None
    customer_state: StateCode | None = None


@router.get("/order-items", summary="Order item records", dependencies=can_read_orders)
def list_order_items(
    engine: ReadEngine, q: Annotated[OrderItemsQuery, Query()]
) -> Paged[OrderItemRecord]:
    with read_only(engine) as conn:
        t = fct_order_items
        stmt = select(t).where(
            window_clause(t, q.window),
            *date_filters(t.c.purchase_date, q),
            *equals_filters(
                t,
                {
                    "category_en": q.category,
                    "seller_id": q.seller_id,
                    "seller_state": q.seller_state,
                    "customer_state": q.customer_state,
                },
            ),
        )
        ordered = stmt.order_by(*order_by(t, q, ["order_id", "order_item_id"]))
        data, page = fetch_page(conn, ordered, q, OrderItemRecord)
        return Paged(data=data, page=page, scope=Scope.from_meta(read_meta(conn), window=q.window))
