"""Admin only: read the audit log, the chatbot's turns, and list users. Reads are audited too."""

import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Any, ClassVar, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, IPvAnyAddress
from sqlalchemy import Connection, select

from coreops_api.app_tables import audit_log, chat_turns
from coreops_api.auth.deps import require
from coreops_api.auth.permissions import Permission
from coreops_api.auth.roles import Role
from coreops_api.auth.users import list_users
from coreops_api.db import ReadEngine, read_only
from coreops_api.marts.params import DateRangeQuery, PageQuery
from coreops_api.marts.query import PageInfo, fetch_page
from coreops_api.routes.common import ERRORS

router = APIRouter(prefix="/v1/admin", tags=["admin"], responses=ERRORS)

AuditEvent = Literal[
    "api_request",
    "login_succeeded",
    "login_failed",
    "login_rate_limited",
    "auth_failed",
    "access_denied",
]


class AuditEntry(BaseModel):
    id: int
    occurred_at: datetime
    request_id: uuid.UUID
    event: str
    user_id: uuid.UUID | None
    user_email: str | None
    role: str | None
    method: str
    route: str
    path_params: dict[str, Any]
    query_params: dict[str, Any]
    status_code: int
    duration_ms: float
    client_ip: IPvAnyAddress | None
    user_agent: str | None


class AuditPage(BaseModel):
    data: list[AuditEntry]
    page: PageInfo


class AuditQuery(PageQuery, DateRangeQuery):
    SORTABLE: ClassVar[tuple[str, ...]] = ("id",)
    DEFAULT_SORT: ClassVar[str] = "-id"

    user_email: str | None = Field(default=None, max_length=254)
    event: AuditEvent | None = None
    route: str | None = Field(default=None, max_length=200, examples=["/v1/orders"])
    date_from: date | None = Field(default=None, description="First day (UTC), inclusive.")
    date_to: date | None = Field(default=None, description="Last day (UTC), inclusive.")


@router.get(
    "/audit-log",
    summary="The audit log, newest first",
    dependencies=[Depends(require(Permission.AUDIT_READ))],
)
def read_audit_log(engine: ReadEngine, q: Annotated[AuditQuery, Query()]) -> AuditPage:
    with read_only(engine) as conn:
        t = audit_log
        stmt = select(t)
        if q.user_email:
            stmt = stmt.where(t.c.user_email == q.user_email.strip().lower())
        if q.event:
            stmt = stmt.where(t.c.event == q.event)
        if q.route:
            stmt = stmt.where(t.c.route == q.route)
        if q.date_from:
            stmt = stmt.where(t.c.occurred_at >= datetime.combine(q.date_from, time(), UTC))
        if q.date_to:
            end = datetime.combine(q.date_to + timedelta(days=1), time(), UTC)
            stmt = stmt.where(t.c.occurred_at < end)
        descending = (q.sort or q.DEFAULT_SORT).startswith("-")
        stmt = stmt.order_by(t.c.id.desc() if descending else t.c.id.asc())
        data, page = fetch_page(conn, stmt, q, AuditEntry)
        return AuditPage(data=data, page=page)


class UserEntry(BaseModel):
    id: uuid.UUID
    email: str
    role: Role
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None


def _users(conn: Connection) -> list[UserEntry]:
    return [UserEntry.model_validate(u.__dict__) for u in list_users(conn)]


@router.get(
    "/users",
    summary="Users (never their password hashes)",
    dependencies=[Depends(require(Permission.USERS_READ))],
)
def read_users(engine: ReadEngine) -> list[UserEntry]:
    with read_only(engine) as conn:
        return _users(conn)


class ChatTurnEntry(BaseModel):
    """One chatbot question as recorded (plan section 9)."""

    id: uuid.UUID
    occurred_at: datetime
    request_id: uuid.UUID
    conversation_id: uuid.UUID
    user_email: str
    role: str
    scope: str
    question: str
    route: str | None
    refusal_kind: str | None
    sql_attempts: list[dict[str, Any]]
    executed_sql: str | None
    views_used: list[str]
    row_count: int | None
    chunks: list[dict[str, Any]]
    answer: str | None
    citations: list[dict[str, Any]]
    rules_applied: list[dict[str, Any]]
    grounding: dict[str, Any] | None
    status: str
    error_code: str | None
    total_cost_usd: float
    duration_ms: float
    eval_run: str | None


class ChatTurnPage(BaseModel):
    data: list[ChatTurnEntry]
    page: PageInfo


class ChatTurnQuery(PageQuery):
    SORTABLE: ClassVar[tuple[str, ...]] = ("occurred_at",)
    DEFAULT_SORT: ClassVar[str] = "-occurred_at"

    user_email: str | None = Field(default=None, max_length=254)
    status: str | None = Field(default=None, max_length=20)


@router.get(
    "/chat-turns",
    summary="Chatbot questions, SQL, documents and answers, newest first",
    dependencies=[Depends(require(Permission.AUDIT_READ))],
)
def read_chat_turns(engine: ReadEngine, q: Annotated[ChatTurnQuery, Query()]) -> ChatTurnPage:
    with read_only(engine) as conn:
        t = chat_turns
        stmt = select(t)
        if q.user_email:
            stmt = stmt.where(t.c.user_email == q.user_email.strip().lower())
        if q.status:
            stmt = stmt.where(t.c.status == q.status)
        descending = (q.sort or q.DEFAULT_SORT).startswith("-")
        stmt = stmt.order_by(t.c.occurred_at.desc() if descending else t.c.occurred_at.asc())
        data, page = fetch_page(conn, stmt, q, ChatTurnEntry)
        return ChatTurnPage(data=data, page=page)
