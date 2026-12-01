"""The as-of date and the rules in force (marts.meta_as_of)."""

from fastapi import APIRouter, Depends

from coreops_api.auth.deps import require
from coreops_api.auth.permissions import Permission
from coreops_api.db import ReadEngine, read_only
from coreops_api.marts.scope import MetaAsOf, read_meta
from coreops_api.routes.common import ERRORS

router = APIRouter(prefix="/v1/meta", tags=["meta"], responses=ERRORS)


@router.get(
    "/as-of",
    summary="As-of date, window bounds, outcome maturity N and the counts they imply",
    dependencies=[Depends(require(Permission.META_READ))],
)
def as_of(engine: ReadEngine) -> MetaAsOf:
    with read_only(engine) as conn:
        return read_meta(conn)
