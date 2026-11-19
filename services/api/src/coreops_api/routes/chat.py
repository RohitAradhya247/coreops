"""The chatbot's endpoints (docs/plans/phase-4.md, sections 8 and 9).

POST /v1/chat/ask       one question; the answer with its SQL, rows, rules, filters and sources
GET  /v1/chat/history   the caller's own recent turns
GET  /v1/docs           the company documents (synthetic)
GET  /v1/docs/{slug}    one document's sections, for citation links

Every role may ask (chat:use); what the answer can contain is limited by the caller's chat login.
"""

import hmac
import re
import time
import uuid
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy import Engine, select, text

from coreops_api.app_tables import chat_turns
from coreops_api.auth.deps import get_settings, require
from coreops_api.auth.permissions import Permission
from coreops_api.auth.users import User
from coreops_api.chat import results
from coreops_api.chat.pipeline import EvalInjection, Turn, run_turn
from coreops_api.chat.schemas import (
    AskRequest,
    ChatAnswer,
    DocumentList,
    DocumentPage,
    DocumentSection,
    DocumentSummary,
    History,
    HistoryTurn,
    RuleApplied,
    Source,
)
from coreops_api.chat.service import SCOPE_OF_ROLE, ChatService
from coreops_api.chat.store import check_spend_guards, conversation_history, write_turn
from coreops_api.config import Settings
from coreops_api.db import get_engine
from coreops_api.errors import ApiError
from coreops_api.routes.common import ERRORS, NOT_FOUND

router = APIRouter(tags=["chat"], responses=ERRORS)
can_chat = Depends(require(Permission.CHAT_USE))
EVAL_RUN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
INJECTION_LIMIT = 2000


def chat_service(request: Request) -> ChatService:
    service: ChatService = request.app.state.chat
    if service.unavailable:
        raise ApiError(503, "chat_unconfigured", "The chatbot isn't configured on this server.")
    return service


def eval_mode(
    settings: Settings,
    run: str | None,
    key: str | None,
    chunk: str | None,
    row: str | None,
) -> tuple[str | None, EvalInjection | None]:
    """An eval run's id and injections, only with the right CHAT_EVAL_KEY (approved 2026-11-15)."""
    if run is None and key is None and chunk is None and row is None:
        return None, None
    expected = settings.chat_eval_key.get_secret_value() if settings.chat_eval_key else None
    if not (expected and key and run and hmac.compare_digest(key, expected)):
        raise ApiError(403, "eval_key_invalid", "Eval mode needs a valid eval key.")
    if not EVAL_RUN.match(run):
        raise ApiError(422, "validation_error", "Invalid eval run id.")
    injection = EvalInjection(
        chunk=chunk[:INJECTION_LIMIT] if chunk else None,
        row_text=row[:INJECTION_LIMIT] if row else None,
    )
    return run, injection if (chunk or row) else None


@router.post("/v1/chat/ask", summary="Ask the chatbot one question", dependencies=[can_chat])
def ask(
    request: Request,
    body: AskRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_engine)],
    service: Annotated[ChatService, Depends(chat_service)],
    eval_run_header: Annotated[str | None, Header(alias="X-CoreOps-Eval-Run")] = None,
    eval_key: Annotated[str | None, Header(alias="X-CoreOps-Eval-Key")] = None,
    inject_chunk: Annotated[str | None, Header(alias="X-CoreOps-Eval-Inject-Chunk")] = None,
    inject_row: Annotated[str | None, Header(alias="X-CoreOps-Eval-Inject-Row")] = None,
) -> ChatAnswer:
    """The answer is plain text. Rows hold money and decimals as exact strings."""
    user: User = request.state.user
    started = time.monotonic()
    eval_run, injection = eval_mode(settings, eval_run_header, eval_key, inject_chunk, inject_row)
    if eval_run is None:
        check_spend_guards(
            engine,
            user.id,
            max_questions=settings.chat_daily_questions_per_user,
            budget_usd=settings.chat_daily_budget_usd,
        )
    conversation_id = body.conversation_id or uuid.uuid4()
    history = conversation_history(engine, user.id, conversation_id) if body.conversation_id else []
    scope = SCOPE_OF_ROLE[user.role]
    turn = Turn(
        request_id=uuid.UUID(str(request.state.request_id)),
        turn_id=uuid.uuid4(),
        conversation_id=conversation_id,
        user=user,
        scope=scope,
        history=history,
        eval_run=eval_run,
        injection=injection,
    )
    deps, recorder = service.deps(scope, engine)
    run_turn(deps, turn, body.question)
    answer = to_answer(turn, test_mode=service.test_mode)
    duration = (time.monotonic() - started) * 1000
    write_turn(engine, turn_row(turn, body.question, answer, recorder.total_cost, duration))
    return answer


def to_answer(turn: Turn, *, test_mode: bool) -> ChatAnswer:
    result = turn.result
    cols = results.columns(result) if result else []
    sources: list[Source] = []
    seen: set[str] = set()
    for chunk, citation in turn.citations:
        if chunk.chunk_id in seen:
            continue
        seen.add(chunk.chunk_id)
        sources.append(
            Source(
                slug=chunk.slug,
                title=chunk.title,
                section=chunk.section_path,
                anchor=chunk.anchor,
                quote=citation.cited_text,
            )
        )
    return ChatAnswer(
        request_id=turn.request_id,
        conversation_id=turn.conversation_id,
        status=turn.status,
        route=turn.route,
        refusal_kind=turn.refusal_kind,
        answer=turn.answer,
        sql=turn.checked.sql if turn.checked else None,
        views=sorted(turn.checked.views) if turn.checked else [],
        columns=cols,
        rows=results.json_rows(result) if result else [],
        row_count=len(result.rows) if result else None,
        truncated=bool(result and result.truncated),
        n_columns=[c.name for c in cols if c.kind == "count"],
        rules_applied=[RuleApplied(code=n.code, text=n.text) for n in turn.notes],
        filters_applied=turn.filters,
        sources=sources,
        warnings=turn.warnings,
        test_mode=test_mode,
    )


def turn_row(
    turn: Turn, question: str, answer: ChatAnswer, cost: Decimal, duration_ms: float
) -> dict[str, Any]:
    return {
        "id": turn.turn_id,
        "request_id": turn.request_id,
        "conversation_id": turn.conversation_id,
        "user_id": turn.user.id,
        "user_email": turn.user.email,
        "role": turn.user.role.value,
        "scope": turn.scope.value,
        "question": question,
        "route": turn.route,
        "refusal_kind": turn.refusal_kind,
        "sql_attempts": turn.sql_attempts,
        "executed_sql": answer.sql,
        "views_used": answer.views,
        "row_count": answer.row_count,
        "truncated": answer.truncated if turn.result else None,
        "db_ms": turn.result.duration_ms if turn.result else None,
        "chunks": [
            {
                "chunk_id": c.chunk_id,
                "similarity": round(c.similarity, 4),
                "eval_injected": c.chunk_id.startswith("eval-injection"),
            }
            for c in turn.chunks
        ],
        "answer": answer.answer[:20000],
        "citations": [s.model_dump() for s in answer.sources],
        "rules_applied": [r.model_dump() for r in answer.rules_applied],
        "grounding": turn.grounding.as_json() if turn.grounding else None,
        "status": turn.status,
        "error_code": turn.error_code,
        "total_cost_usd": cost,
        "duration_ms": round(duration_ms, 1),
        "eval_run": turn.eval_run,
    }


@router.get("/v1/chat/history", summary="Your own recent questions", dependencies=[can_chat])
def history(
    request: Request,
    engine: Annotated[Engine, Depends(get_engine)],
    conversation_id: Annotated[uuid.UUID | None, Query()] = None,
) -> History:
    user: User = request.state.user
    stmt = select(chat_turns).where(chat_turns.c.user_id == user.id)
    if conversation_id is not None:
        stmt = stmt.where(chat_turns.c.conversation_id == conversation_id)
    with engine.connect() as conn:
        rows = conn.execute(stmt.order_by(chat_turns.c.occurred_at.desc()).limit(50)).all()
    return History(data=[HistoryTurn.model_validate(dict(r._mapping)) for r in rows])


@router.get("/v1/docs", summary="The company documents (synthetic)", dependencies=[can_chat])
def documents(engine: Annotated[Engine, Depends(get_engine)]) -> DocumentList:
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT slug, title, version, synthetic FROM rag.documents ORDER BY title")
        ).all()
    return DocumentList(data=[DocumentSummary.model_validate(dict(r._mapping)) for r in rows])


@router.get(
    "/v1/docs/{slug}",
    summary="One company document, by section",
    dependencies=[can_chat],
    responses=NOT_FOUND,
)
def document(slug: str, engine: Annotated[Engine, Depends(get_engine)]) -> DocumentPage:
    with engine.connect() as conn:
        doc = conn.execute(
            text(
                "SELECT doc_id, slug, title, version, synthetic FROM rag.documents WHERE slug = :s"
            ),
            {"s": slug},
        ).one_or_none()
        if doc is None:
            raise ApiError(404, "not_found", "No such document.")
        chunks = conn.execute(
            text(
                "SELECT anchor, section_path, text FROM rag.chunks "
                "WHERE doc_id = :d ORDER BY ordinal"
            ),
            {"d": doc.doc_id},
        ).all()
    sections = [DocumentSection(anchor=a, section=p, text=t) for a, p, t in chunks]
    return DocumentPage(slug=doc.slug, title=doc.title, version=doc.version,
                        synthetic=doc.synthetic, sections=sections)  # fmt: skip
