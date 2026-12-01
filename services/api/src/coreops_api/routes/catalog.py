"""Products and the calendar."""

from typing import Annotated, ClassVar

from fastapi import APIRouter, Depends, Query
from pydantic import Field
from sqlalchemy import select

from coreops_api.auth.deps import require
from coreops_api.auth.permissions import Permission
from coreops_api.db import ReadEngine, read_only
from coreops_api.marts.params import Category, DateRangeQuery, PageQuery
from coreops_api.marts.query import Paged, date_filters, fetch_page, order_by
from coreops_api.marts.schemas import DateRecord, ProductRecord
from coreops_api.marts.scope import Scope, Window, read_meta, window_clause
from coreops_api.marts.tables import dim_date, dim_products
from coreops_api.routes.common import ERRORS

router = APIRouter(
    prefix="/v1",
    tags=["catalog"],
    responses=ERRORS,
    dependencies=[Depends(require(Permission.CATALOG_READ))],
)


class ProductsQuery(PageQuery):
    SORTABLE: ClassVar[tuple[str, ...]] = ("product_id",)
    DEFAULT_SORT: ClassVar[str] = "product_id"

    category: Category | None = Field(default=None, description="English category name.")


@router.get("/products", summary="Product records")
def list_products(engine: ReadEngine, q: Annotated[ProductsQuery, Query()]) -> Paged[ProductRecord]:
    with read_only(engine) as conn:
        t = dim_products
        stmt = select(t)
        if q.category:
            stmt = stmt.where(t.c.category_en == q.category)
        data, page = fetch_page(
            conn, stmt.order_by(*order_by(t, q, ["product_id"])), q, ProductRecord
        )
        return Paged(data=data, page=page, scope=Scope.from_meta(read_meta(conn)))


class DatesQuery(PageQuery, DateRangeQuery):
    SORTABLE: ClassVar[tuple[str, ...]] = ("date_day",)
    DEFAULT_SORT: ClassVar[str] = "date_day"

    window: Window = Field(default=Window.ALL, description="Calendar window; default all.")


@router.get("/dates", summary="The calendar, with each day's window")
def list_dates(engine: ReadEngine, q: Annotated[DatesQuery, Query()]) -> Paged[DateRecord]:
    with read_only(engine) as conn:
        t = dim_date
        stmt = select(t).where(window_clause(t, q.window), *date_filters(t.c.date_day, q))
        data, page = fetch_page(conn, stmt.order_by(*order_by(t, q, ["date_day"])), q, DateRecord)
        return Paged(data=data, page=page, scope=Scope.from_meta(read_meta(conn), window=q.window))
