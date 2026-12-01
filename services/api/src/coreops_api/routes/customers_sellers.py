"""Customer and seller records. Their metrics come straight from the dims: customers are
core-window figures, seller rates are mature-only (see each field's description)."""

from typing import Annotated, ClassVar

from fastapi import APIRouter, Depends, Path, Query
from pydantic import Field
from sqlalchemy import select

from coreops_api.auth.deps import require
from coreops_api.auth.permissions import Permission
from coreops_api.db import ReadEngine, read_only
from coreops_api.errors import ApiError
from coreops_api.marts.params import Hex32, PageQuery, StateCode
from coreops_api.marts.query import Paged, fetch_page, order_by
from coreops_api.marts.schemas import CustomerRecord, SellerRecord
from coreops_api.marts.scope import Scope, read_meta
from coreops_api.marts.tables import dim_customers, dim_sellers
from coreops_api.routes.common import ERRORS, NOT_FOUND

router = APIRouter(prefix="/v1", responses=ERRORS)
can_read_customers = [Depends(require(Permission.CUSTOMERS_READ))]
can_read_sellers = [Depends(require(Permission.SELLERS_READ))]


class CustomersQuery(PageQuery):
    SORTABLE: ClassVar[tuple[str, ...]] = ("gmv_brl", "recency_days", "core_orders")
    DEFAULT_SORT: ClassVar[str] = "-gmv_brl"

    state: StateCode | None = None
    min_core_orders: int | None = Field(default=None, ge=0)


@router.get(
    "/customers", tags=["customers"], summary="Customer records", dependencies=can_read_customers
)
def list_customers(
    engine: ReadEngine, q: Annotated[CustomersQuery, Query()]
) -> Paged[CustomerRecord]:
    with read_only(engine) as conn:
        t = dim_customers
        stmt = select(t)
        if q.state:
            stmt = stmt.where(t.c.customer_state == q.state)
        if q.min_core_orders is not None:
            stmt = stmt.where(t.c.core_orders >= q.min_core_orders)
        ordered = stmt.order_by(*order_by(t, q, ["customer_unique_id"]))
        data, page = fetch_page(conn, ordered, q, CustomerRecord)
        return Paged(data=data, page=page, scope=Scope.from_meta(read_meta(conn)))


@router.get(
    "/customers/{customer_unique_id}",
    tags=["customers"],
    summary="One customer",
    dependencies=can_read_customers,
    responses=NOT_FOUND,
)
def get_customer(
    engine: ReadEngine, customer_unique_id: Annotated[Hex32, Path()]
) -> CustomerRecord:
    with read_only(engine) as conn:
        t = dim_customers
        row = conn.execute(
            select(t).where(t.c.customer_unique_id == customer_unique_id)
        ).one_or_none()
        if row is None:
            raise ApiError(404, "not_found", "No customer with that id.")
        return CustomerRecord.model_validate(dict(row._mapping))


class SellersQuery(PageQuery):
    SORTABLE: ClassVar[tuple[str, ...]] = ("gmv_brl", "late_rate", "avg_review_score")
    DEFAULT_SORT: ClassVar[str] = "-gmv_brl"

    state: StateCode | None = None
    min_mature_delivered_orders: int | None = Field(
        default=None, ge=0, description="Hide sellers whose rates rest on too few orders."
    )


@router.get(
    "/sellers",
    tags=["sellers"],
    summary="Seller records and metrics",
    dependencies=can_read_sellers,
)
def list_sellers(engine: ReadEngine, q: Annotated[SellersQuery, Query()]) -> Paged[SellerRecord]:
    with read_only(engine) as conn:
        t = dim_sellers
        stmt = select(t)
        if q.state:
            stmt = stmt.where(t.c.seller_state == q.state)
        if q.min_mature_delivered_orders is not None:
            stmt = stmt.where(t.c.mature_delivered_orders >= q.min_mature_delivered_orders)
        data, page = fetch_page(
            conn, stmt.order_by(*order_by(t, q, ["seller_id"])), q, SellerRecord
        )
        return Paged(data=data, page=page, scope=Scope.from_meta(read_meta(conn)))


@router.get(
    "/sellers/{seller_id}",
    tags=["sellers"],
    summary="One seller",
    dependencies=can_read_sellers,
    responses=NOT_FOUND,
)
def get_seller(engine: ReadEngine, seller_id: Annotated[Hex32, Path()]) -> SellerRecord:
    with read_only(engine) as conn:
        t = dim_sellers
        row = conn.execute(select(t).where(t.c.seller_id == seller_id)).one_or_none()
        if row is None:
            raise ApiError(404, "not_found", "No seller with that id.")
        return SellerRecord.model_validate(dict(row._mapping))
