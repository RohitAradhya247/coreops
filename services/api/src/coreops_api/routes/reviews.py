"""Review records (with comment text) and the review summary.

Records default to mature orders; the summary ALWAYS counts mature orders only.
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
    fetch_capped,
    fetch_page,
    group_label,
    order_by,
)
from coreops_api.marts.schemas import ReviewRecord, ReviewSummary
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
from coreops_api.marts.tables import fct_orders, fct_reviews
from coreops_api.routes.common import ERRORS

router = APIRouter(prefix="/v1/reviews", tags=["reviews"], responses=ERRORS)
r = fct_reviews
SCORES = (1, 2, 3, 4, 5)


class ReviewsQuery(PageQuery, DateRangeQuery):
    SORTABLE: ClassVar[tuple[str, ...]] = ("purchase_date", "review_score")
    DEFAULT_SORT: ClassVar[str] = "-purchase_date"

    maturity: Maturity = Field(
        default=Maturity.MATURE,
        description="Default mature. Ask for not_mature/all explicitly to see recent reviews.",
    )
    window: Window = Field(default=Window.CORE, description="Purchase window; default core.")
    score: int | None = Field(default=None, ge=1, le=5)
    has_comment: bool | None = Field(default=None, description="Has a comment message.")


@router.get(
    "",
    summary="Review records, including comment text (default: mature core orders)",
    dependencies=[Depends(require(Permission.REVIEWS_READ))],
)
def list_reviews(engine: ReadEngine, q: Annotated[ReviewsQuery, Query()]) -> Paged[ReviewRecord]:
    with read_only(engine) as conn:
        stmt = select(r).where(
            window_clause(r, q.window),
            maturity_clause(r, q.maturity),
            *date_filters(r.c.purchase_date, q),
        )
        if q.score is not None:
            stmt = stmt.where(r.c.review_score == q.score)
        if q.has_comment is not None:
            has = r.c.review_comment_message.is_not(None)
            stmt = stmt.where(has if q.has_comment else ~has)
        data, page = fetch_page(conn, stmt.order_by(*order_by(r, q, ["order_id"])), q, ReviewRecord)
        scope = Scope.from_meta(read_meta(conn), window=q.window, maturity=q.maturity)
        return Paged(data=data, page=page, scope=scope)


class ReviewGroup(StrEnum):
    NONE = "none"
    CUSTOMER_STATE = "customer_state"
    MONTH = "month"


class ReviewSummaryQuery(DateRangeQuery, StrictQuery):
    customer_state: StateCode | None = None
    group_by: ReviewGroup = ReviewGroup.NONE


def _review_metrics() -> list[ColumnElement[Any]]:
    score = r.c.review_score
    return [
        func.count().label("reviews"),
        func.avg(score).label("avg_score"),
        func.avg(cast(score <= 2, Integer)).label("share_score_1_2"),
        func.avg(cast(score == 5, Integer)).label("share_score_5"),
        *(func.count().filter(score == s).label(f"score_{s}") for s in SCORES),
        func.avg(r.c.answer_lag_days).label("avg_answer_lag_days"),
    ]


@router.get(
    "/summary",
    summary="Review score and answer lag over MATURE orders only",
    dependencies=[Depends(require(Permission.SUMMARY_READ))],
)
def review_summary(
    engine: ReadEngine, q: Annotated[ReviewSummaryQuery, Query()]
) -> Listing[ReviewSummary]:
    """Clipped to the mature range like the delivery summary; n = 0 gives null metrics."""
    with read_only(engine) as conn:
        meta = read_meta(conn)
        start, end = outcome_range(meta, q.date_from, q.date_to)
        group: ColumnElement[Any] | None = {
            ReviewGroup.NONE: None,
            ReviewGroup.CUSTOMER_STATE: fct_orders.c.customer_state,
            ReviewGroup.MONTH: cast(func.date_trunc("month", r.c.purchase_date), Date),
        }[q.group_by]
        metrics = _review_metrics()
        columns = metrics if group is None else [group.label("group"), *metrics]
        stmt = (
            select(*columns)
            .select_from(r.join(fct_orders, fct_orders.c.order_id == r.c.order_id))
            .where(mature_only(r), r.c.purchase_date.between(start, end))
        )
        if q.customer_state:
            stmt = stmt.where(fct_orders.c.customer_state == q.customer_state)
        if group is not None:
            stmt = stmt.group_by(group).order_by(group)
        data = []
        for row in fetch_capped(conn, stmt):
            m = row._mapping
            data.append(
                ReviewSummary.model_validate(
                    {
                        **m,
                        "group": group_label(m.get("group")),
                        "score_counts": {str(s): m[f"score_{s}"] for s in SCORES},
                    }
                )
            )
        scope = Scope.from_meta(
            meta, window=Window.CORE, maturity=Maturity.MATURE, effective=(start, end)
        )
        return Listing(data=data, scope=scope)
