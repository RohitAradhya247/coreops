"""Chat records in the app schema: LLM calls, turns, ownership, spend guards (plan 7 and 9).

As with the audit log (Phase 2), nothing leaves unaudited: if an llm_calls or chat_turns insert
fails, the request ends with 503 and no answer.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, time
from decimal import Decimal
from typing import Any

import structlog
from sqlalchemy import Engine, exists, func, insert, select

from coreops_api.app_tables import chat_turns, llm_calls
from coreops_api.errors import ApiError
from coreops_core.llm import CallRecord

log = structlog.get_logger(__name__)

HISTORY_TURNS = 2  # previous questions the SQL writer sees (approved 2026-11-15)


def audit_unavailable() -> ApiError:
    return ApiError(503, "audit_unavailable", "The request could not be recorded. Try again.")


class LlmCallRecorder:
    """Writes each LLM call to app.llm_calls as it happens and sums the turn's cost."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.total_cost = Decimal(0)

    def record(self, call: CallRecord) -> None:
        ctx = call.request.context
        row = {
            "request_id": ctx.request_id,
            "chat_turn_id": ctx.chat_turn_id,
            "user_id": ctx.user_id,
            "role": ctx.role,
            "feature": call.request.feature,
            "provider": call.provider,
            "model_requested": call.request.model,
            "model_served": call.model_served,
            "input_tokens": call.usage.input_tokens,
            "output_tokens": call.usage.output_tokens,
            "cache_creation_input_tokens": call.usage.cache_creation_input_tokens,
            "cache_read_input_tokens": call.usage.cache_read_input_tokens,
            "cost_usd": call.cost_usd,
            "latency_ms": call.latency_ms,
            "status": call.status,
            "stop_reason": call.stop_reason,
            "attempt": call.request.attempt,
            "provider_request_id": call.provider_request_id,
            "eval_run": ctx.eval_run,
        }
        try:
            with self.engine.begin() as conn:
                conn.execute(insert(llm_calls).values(**row))
        except Exception as exc:
            log.error("llm_call_record_failed", error_type=type(exc).__name__)
            raise audit_unavailable() from exc
        self.total_cost += call.cost_usd


def write_turn(engine: Engine, row: dict[str, Any]) -> None:
    try:
        with engine.begin() as conn:
            conn.execute(insert(chat_turns).values(**row))
    except Exception as exc:
        log.error("chat_turn_record_failed", error_type=type(exc).__name__)
        raise audit_unavailable() from exc


def conversation_history(
    engine: Engine, user_id: uuid.UUID, conversation_id: uuid.UUID
) -> list[tuple[str, str | None]]:
    """The caller's own last turns in this conversation, oldest first.

    Raises 404 if the conversation has no turn by this user: someone else's conversation looks
    exactly like one that doesn't exist (approved 2026-11-15).
    """
    with engine.connect() as conn:
        rows = conn.execute(
            select(chat_turns.c.question, chat_turns.c.executed_sql)
            .where(
                chat_turns.c.conversation_id == conversation_id,
                chat_turns.c.user_id == user_id,
            )
            .order_by(chat_turns.c.occurred_at.desc())
            .limit(HISTORY_TURNS)
        ).all()
    if not rows:
        raise ApiError(404, "conversation_not_found", "No such conversation.")
    return [(str(q), s) for q, s in reversed(rows)]


@dataclass(frozen=True)
class Usage:
    questions_today: int
    cost_today: Decimal


SCRIPTED_PROVIDER = "scripted"


def todays_usage(engine: Engine, user_id: uuid.UUID) -> Usage:
    """Today's (UTC) questions by this user and LLM cost by everyone.

    Left out of both: eval runs (approval item 6) and scripted-model calls, whose token counts
    and costs are made up by the test provider and must not use up the real budget or caps. A
    turn counts as scripted when any of its LLM calls was answered by the scripted provider.
    """
    start = datetime.combine(datetime.now(UTC).date(), time.min, tzinfo=UTC)
    scripted_turn = exists().where(
        llm_calls.c.request_id == chat_turns.c.request_id,
        llm_calls.c.provider == SCRIPTED_PROVIDER,
    )
    with engine.connect() as conn:
        questions = conn.execute(
            select(func.count()).where(
                chat_turns.c.user_id == user_id,
                chat_turns.c.occurred_at >= start,
                chat_turns.c.eval_run.is_(None),
                ~scripted_turn,
            )
        ).scalar_one()
        cost = conn.execute(
            select(func.coalesce(func.sum(llm_calls.c.cost_usd), 0)).where(
                llm_calls.c.occurred_at >= start,
                llm_calls.c.eval_run.is_(None),
                llm_calls.c.provider != SCRIPTED_PROVIDER,
            )
        ).scalar_one()
    return Usage(int(questions), Decimal(cost))


def check_spend_guards(
    engine: Engine, user_id: uuid.UUID, *, max_questions: int, budget_usd: Decimal
) -> None:
    usage = todays_usage(engine, user_id)
    if usage.questions_today >= max_questions:
        raise ApiError(
            429,
            "chat_daily_limit",
            f"You have asked {max_questions} questions today, the daily limit. "
            "Try again tomorrow (UTC).",
        )
    if usage.cost_today >= budget_usd:
        raise ApiError(503, "chat_paused", "Chat is paused until tomorrow (daily budget reached).")
