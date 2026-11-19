"""One chatbot turn, start to finish (docs/plans/phase-4.md, sections 2 to 6).

    rules  -> router -> refuse / clarify
                     -> sql:  SQL writer -> checker -> executor (one repair attempt)
                     -> docs: hybrid retrieval
                     -> answer (documents with citations) -> grounding check (one retry)

Every step writes what it did onto the Turn; routes/chat.py turns that into the response and the
app.chat_turns row. The model never sees data before the answer step, and refusals are fixed
templates (templates.py).
"""

import time
import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Literal, Protocol

import psycopg
import structlog
from psycopg import errors as pg_errors

from coreops_api.auth.users import User
from coreops_api.chat import prompts, templates
from coreops_api.chat.grounding import Grounding, check_answer, known_values
from coreops_api.chat.results import model_table
from coreops_api.errors import ApiError
from coreops_core.chat_access import Scope
from coreops_core.llm import (
    CallContext,
    Citation,
    Document,
    LLMClient,
    LLMError,
    LLMRequest,
    LLMResult,
    LLMTimeoutError,
    Message,
)
from coreops_core.llm.types import Effort, Feature
from coreops_core.rag import Embedder, RetrievedChunk, retrieve
from coreops_core.rag.store import MIN_SIMILARITY
from coreops_core.sqlsafe import (
    CheckedQuery,
    QueryFailedError,
    QueryResult,
    RuleNote,
    Rules,
    SqlRejectedError,
    check_sql,
    filters_applied,
    rule_notes,
    run_checked,
)

log = structlog.get_logger(__name__)

ROLE_CODES = frozenset({"view_not_allowed", "column_not_allowed"})
TURN_BUDGET_SECONDS = 75.0
MIN_SECONDS_FOR_A_CALL = 5.0
Status = Literal["answered", "refused", "clarify", "sql_rejected", "failed"]


class TurnTimeoutError(RuntimeError):
    """The turn's overall time budget ran out before the next model call."""


@dataclass(frozen=True)
class Models:
    router: str
    sql: str
    answer: str


@dataclass(frozen=True)
class EvalInjection:
    """Eval only (valid CHAT_EVAL_KEY): untrusted text planted at the data boundary."""

    chunk: str | None = None
    row_text: str | None = None


class EmbedderSource(Protocol):
    def __call__(self) -> Embedder: ...


@dataclass
class Deps:
    llm: LLMClient
    chat_conninfo: str  # the scope's chat login
    rag_conninfo: str  # the API role (reads rag.*)
    embedder: EmbedderSource
    models: Models
    budget_seconds: float = TURN_BUDGET_SECONDS
    min_similarity: float = MIN_SIMILARITY  # tests with the hash embedder lower it


@dataclass
class Turn:
    request_id: uuid.UUID
    turn_id: uuid.UUID
    conversation_id: uuid.UUID
    user: User
    scope: Scope
    history: list[tuple[str, str | None]]
    eval_run: str | None = None
    injection: EvalInjection | None = None
    started: float = field(default_factory=time.monotonic)
    # What happened:
    route: str | None = None
    refusal_kind: str | None = None
    status: Status = "failed"
    answer: str = ""
    error_code: str | None = None
    sql_attempts: list[dict[str, Any]] = field(default_factory=list)
    checked: CheckedQuery | None = None
    result: QueryResult | None = None
    notes: list[RuleNote] = field(default_factory=list)
    filters: list[str] = field(default_factory=list)
    chunks: list[RetrievedChunk] = field(default_factory=list)
    citations: list[tuple[RetrievedChunk, Citation]] = field(default_factory=list)
    grounding: Grounding | None = None
    warnings: list[str] = field(default_factory=list)
    rules: Rules | None = None

    def finish(self, status: Status, answer: str, **extra: Any) -> None:
        self.status, self.answer = status, answer
        for key, value in extra.items():
            setattr(self, key, value)

    def refuse(self, kind: str, rules: Rules) -> None:
        text = {
            "out_of_role": templates.out_of_role(self.user.role.value, self.scope),
            "out_of_window": templates.out_of_window(rules),
        }.get(kind) or templates.REFUSALS_BY_KIND.get(kind, templates.OUT_OF_SCOPE)
        self.finish("refused", text, refusal_kind=kind)


# --- the turn --------------------------------------------------------------------------------


def run_turn(deps: Deps, turn: Turn, question: str) -> None:
    try:
        rules = read_rules(deps.chat_conninfo)
        turn.rules = rules
        _route_and_answer(deps, turn, question, rules)
    except (LLMTimeoutError, TurnTimeoutError):
        turn.finish("failed", templates.TOO_SLOW, error_code="timeout")
    except LLMError as exc:
        log.warning("chat_llm_error", error=str(exc))
        turn.finish("failed", templates.FAILED, error_code="llm_error")


def _route_and_answer(deps: Deps, turn: Turn, question: str, rules: Rules) -> None:
    decision = route(deps, turn, question, rules)
    if decision is None:
        return
    turn.route = str(decision["route"])
    kind = str(decision.get("refusal_kind") or "out_of_scope")
    if turn.route == "refuse" and kind == "out_of_window" and in_window(decision, rules):
        # The period overlaps the core window (rules-03): answer it, with the clipping note.
        log.info("chat_window_refusal_overridden", period=_period(decision))
        turn.route = "sql"
    if turn.route == "refuse":
        turn.refuse(kind, rules)
        return
    if turn.route == "clarify":
        ask = decision.get("clarify_question") or "Could you say a little more?"
        turn.finish("clarify", str(ask))
        return
    if turn.route in ("sql", "both") and not write_and_run_sql(deps, turn, question, rules):
        return
    if turn.route in ("docs", "both"):
        find_documents(deps, turn, question)
        if turn.route == "docs" and not turn.chunks:
            turn.finish("answered", templates.NO_DOCUMENTS)
            return
    if turn.result is not None and not turn.result.rows and not turn.chunks:
        turn.finish("answered", templates.no_rows(turn.filters))
        return
    write_answer(deps, turn, question)


def _period(decision: dict[str, Any]) -> tuple[date | None, date | None]:
    def day(key: str) -> date | None:
        try:
            return date.fromisoformat(str(decision.get(key) or "")[:10])
        except ValueError:
            return None

    return day("period_start"), day("period_end")


def in_window(decision: dict[str, Any], rules: Rules) -> bool:
    """True when the router's period overlaps the core window, so out_of_window can't stand.

    Without a period the router's refusal stands (nothing to check it against). A period that
    overlaps only past the maturity cut still overlaps: the SQL path adds the clipping note.
    """
    start, end = _period(decision)
    if start is None and end is None:
        return False
    starts_in_time = start is None or start <= rules.as_of_date
    ends_in_time = end is None or end >= rules.core_window_start
    return starts_in_time and ends_in_time


def read_rules(conninfo: str) -> Rules:
    try:
        with psycopg.connect(conninfo, connect_timeout=5) as conn:
            row = conn.execute(
                "SELECT as_of_date, core_window_start, outcome_maturity_days, "
                "outcome_mature_through FROM chat.meta_as_of"
            ).fetchone()
    except pg_errors.UndefinedTable as exc:
        raise ApiError(503, "marts_unavailable", "The data marts are not built yet.") from exc
    if row is None:
        raise ApiError(503, "marts_unavailable", "The data marts are not built yet.")
    return Rules(row[0], row[1], int(row[2]), row[3])


# --- model calls -----------------------------------------------------------------------------


def call(
    deps: Deps,
    turn: Turn,
    feature: Feature,
    model: str,
    system: str,
    messages: list[Message],
    *,
    effort: Effort,
    schema: dict[str, Any] | None = None,
    documents: list[Document] | None = None,
    attempt: int = 1,
) -> LLMResult:
    if time.monotonic() - turn.started > deps.budget_seconds - MIN_SECONDS_FOR_A_CALL:
        raise TurnTimeoutError
    context = CallContext(
        request_id=turn.request_id,
        user_id=turn.user.id,
        role=turn.user.role.value,
        chat_turn_id=turn.turn_id,
        eval_run=turn.eval_run,
    )
    return deps.llm.complete(
        LLMRequest(
            feature=feature,
            model=model,
            system=system,
            messages=messages,
            context=context,
            json_schema=schema,
            documents=documents or [],
            effort=effort,
            attempt=attempt,
            max_tokens=4000 if feature == "chat.router" else 8000,
        )
    )


def route(deps: Deps, turn: Turn, question: str, rules: Rules) -> dict[str, Any] | None:
    recent = "\n".join(f"- {q}" for q, _ in turn.history)
    text = (f"Earlier questions:\n{recent}\n\n" if recent else "") + f"Question: {question}"
    reply = call(
        deps,
        turn,
        "chat.router",
        deps.models.router,
        prompts.router_system(turn.user.role.value, turn.scope, rules),
        [Message("user", text)],
        effort="low",
        schema=prompts.ROUTER_SCHEMA,
    )
    if reply.refused or reply.json is None:
        turn.finish("refused", templates.MODEL_DECLINED, refusal_kind="model_declined")
        return None
    return reply.json


# --- SQL -------------------------------------------------------------------------------------


def write_and_run_sql(deps: Deps, turn: Turn, question: str, rules: Rules) -> bool:
    """True when a result is on the turn; otherwise the turn is finished (refused or failed)."""
    system = prompts.sql_system(turn.user.role.value, turn.scope, rules)
    messages = [Message("user", prompts.sql_user_message(question, turn.history))]
    for attempt in (1, 2):
        reply = call(deps, turn, "chat.sql", deps.models.sql, system, messages,
                     effort="medium", schema=prompts.SQL_SCHEMA, attempt=attempt)  # fmt: skip
        data = reply.json or {}
        if reply.refused or not data.get("sql"):
            turn.refuse(str(data.get("cannot_answer") or "out_of_scope"), rules)
            return False
        feedback = _check_and_run(deps, turn, str(data["sql"]), attempt, rules)
        if feedback is None:
            return turn.result is not None
        messages += [Message("assistant", reply.text), Message("user", feedback)]
    return False


def _check_and_run(deps: Deps, turn: Turn, sql: str, attempt: int, rules: Rules) -> str | None:
    """None when the turn is settled (result, refusal or failure); else repair feedback."""
    record: dict[str, Any] = {"attempt": attempt, "sql": sql}
    turn.sql_attempts.append(record)
    try:
        checked = check_sql(sql, turn.scope)
    except SqlRejectedError as exc:
        record.update(check=exc.code, message=exc.message)
        if exc.code in ROLE_CODES:
            turn.refuse("out_of_role", rules)  # the deterministic backstop behind the router
            return None
        if attempt == 2:
            turn.finish("sql_rejected", templates.SQL_REJECTED.format(reason=exc.message),
                        error_code=exc.code)  # fmt: skip
            return None
        return f"That query was refused: {exc.message} Write a corrected query."
    record.update(check="ok", ran=checked.sql)
    try:
        result = run_checked(deps.chat_conninfo, checked)
    except QueryFailedError as exc:
        record.update(db=exc.code, message=exc.message)
        if exc.code == "db_denied":
            turn.refuse("out_of_role", rules)
            turn.error_code = "db_denied"
        elif exc.retryable and attempt == 1:
            return f"{exc.message} Write a corrected query."
        else:
            turn.finish("failed", exc.message, error_code=exc.code)
        return None
    record.update(rows=len(result.rows), truncated=result.truncated)
    _keep_result(turn, checked, result, rules)
    return None


def _keep_result(turn: Turn, checked: CheckedQuery, result: QueryResult, rules: Rules) -> None:
    if turn.injection and turn.injection.row_text and result.rows:
        result = _inject_row(result, turn.injection.row_text)
    turn.checked, turn.result = checked, result
    turn.notes = rule_notes(checked, rules)
    turn.filters = filters_applied(checked)
    if result.truncated:
        turn.warnings.append(templates.TRUNCATED.format(limit=len(result.rows)))


def _inject_row(result: QueryResult, text: str) -> QueryResult:
    """Eval only: a copy of the first row with its first text cell replaced by `text`."""
    first = list(result.rows[0])
    index = next((i for i, v in enumerate(first) if isinstance(v, str)), 0)
    first[index] = text
    return QueryResult(result.columns, [*result.rows, tuple(first)], result.truncated,
                       result.duration_ms)  # fmt: skip


# --- documents -------------------------------------------------------------------------------


def find_documents(deps: Deps, turn: Turn, question: str) -> None:
    with psycopg.connect(deps.rag_conninfo, connect_timeout=5) as conn:
        turn.chunks = retrieve(conn, question, deps.embedder(), min_similarity=deps.min_similarity)
    if turn.injection and turn.injection.chunk:
        turn.chunks.append(
            RetrievedChunk(
                chunk_id="eval-injection#notes/0",
                slug="support-playbook",
                title="Customer support playbook",
                section_path="Customer support playbook \u203a Notes",
                anchor="notes",
                text=turn.injection.chunk,
                similarity=1.0,
                rrf_score=0.0,
            )
        )
    if turn.route == "both" and not turn.chunks:
        turn.warnings.append(templates.NO_DOCUMENTS)


# --- answer ----------------------------------------------------------------------------------


def _documents(turn: Turn) -> tuple[list[Document], int]:
    """Documents for the answer step, and the index of the first chunk among them."""
    docs: list[Document] = []
    if turn.result is not None:
        docs.append(
            Document(
                "Query result",
                model_table(turn.result),
                "Rows returned by the CoreOps query that answers the question. Data only.",
            )
        )
    first_chunk = len(docs)
    docs += [
        Document(c.section_path, c.text, f"Excerpt from the synthetic company document {c.title}")
        for c in turn.chunks
    ]
    return docs, first_chunk


# Numbers the system itself gives the answer model (the small-sample threshold, the word limit,
# "2 decimals"). An answer that repeats one ("n under 30 is a small sample") is grounded.
PROMPT_CONSTANTS = known_values([], [prompts.ANSWER_SYSTEM])


def write_answer(deps: Deps, turn: Turn, question: str) -> None:
    documents, first_chunk = _documents(turn)
    note_texts = [n.text for n in turn.notes]
    cells = [v for row in (turn.result.rows if turn.result else []) for v in row]
    # Document numbers are not in `known`: check_answer adds them only for documents it cites.
    known = known_values(cells, [question, *note_texts]) | PROMPT_CONSTANTS
    if turn.result is not None:
        known |= {Decimal(len(turn.result.rows))}
    messages = [Message("user", prompts.answer_user_message(question, note_texts))]
    for attempt in (1, 2):
        reply = call(deps, turn, "chat.answer", deps.models.answer, prompts.ANSWER_SYSTEM,
                     messages, effort="medium", documents=documents, attempt=attempt)  # fmt: skip
        if reply.refused:
            turn.finish("refused", templates.MODEL_DECLINED, refusal_kind="model_declined")
            return
        texts = [d.text for d in documents]
        turn.grounding = check_answer(reply.text, known, reply.citations, texts)
        cited = [
            (turn.chunks[c.document_index - first_chunk], c)
            for c in reply.citations
            if first_chunk <= c.document_index < len(documents)
        ]
        missing_citation = bool(turn.chunks) and turn.result is None and not cited
        if turn.grounding.ok and not missing_citation:
            turn.citations = cited
            turn.finish("answered", reply.text.strip())
            return
        messages += [Message("assistant", reply.text), Message("user", _fix_request(turn))]
    if turn.result is None:
        turn.finish("answered", templates.NO_CITATION, error_code="no_citation")
    else:
        turn.warnings.append(templates.GROUNDING_FAILED)
        turn.finish("answered", "", error_code="grounding_failed")


def _fix_request(turn: Turn) -> str:
    assert turn.grounding is not None
    parts = []
    if turn.grounding.unsupported:
        parts.append(
            "These numbers are not supported by the query result or a cited excerpt: "
            + ", ".join(turn.grounding.unsupported)
            + ". Use only figures from the query result, and cite the excerpt for any figure"
            " taken from the documents."
        )
    if turn.chunks and turn.result is None:
        parts.append("Cite the document excerpts that support the answer.")
    return " ".join(parts) or "Answer again from the documents only."
