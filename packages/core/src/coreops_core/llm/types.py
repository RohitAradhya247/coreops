"""Provider-neutral request and result types for the LLM wrapper (docs/plans/phase-4.md, sec. 7)."""

import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal

Effort = Literal["low", "medium", "high"]
Feature = Literal["chat.router", "chat.sql", "chat.answer"]


@dataclass(frozen=True)
class CallContext:
    """Who and what a call is for: written to app.llm_calls with every call."""

    request_id: uuid.UUID
    user_id: uuid.UUID | None = None
    role: str | None = None
    chat_turn_id: uuid.UUID | None = None
    eval_run: str | None = None


@dataclass(frozen=True)
class Message:
    role: Literal["user", "assistant"]
    text: str


@dataclass(frozen=True)
class Document:
    """Untrusted text the model may read and cite (a document chunk, a query result)."""

    title: str
    text: str
    context: str | None = None  # shown to the model with the document, not citable


@dataclass(frozen=True)
class LLMRequest:
    feature: Feature
    model: str
    system: str
    messages: list[Message]
    context: CallContext
    # Structured output: the reply is JSON matching this schema (router, SQL writer).
    json_schema: dict[str, Any] | None = None
    # Documents attached to the last user message, with citations enabled (answer step).
    documents: list[Document] = field(default_factory=list)
    max_tokens: int = 8000
    effort: Effort = "medium"
    attempt: int = 1


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0


@dataclass(frozen=True)
class Citation:
    document_index: int  # index into LLMRequest.documents
    cited_text: str  # the exact text quoted from that document
    answer_text: str  # the part of the answer this citation backs


@dataclass(frozen=True)
class LLMResult:
    text: str
    stop_reason: str | None
    model_served: str
    usage: Usage
    cost_usd: Decimal
    latency_ms: float
    citations: list[Citation] = field(default_factory=list)
    json: dict[str, Any] | None = None
    provider_request_id: str | None = None

    @property
    def refused(self) -> bool:
        return self.stop_reason == "refusal"


class LLMError(RuntimeError):
    """A call failed. `status` is what app.llm_calls records: error or timeout."""

    status: str = "error"


class LLMTimeoutError(LLMError):
    status = "timeout"


class LLMUnavailableError(LLMError):
    """The provider couldn't be reached or refused our credentials, after the SDK's retries."""


class LLMNotConfiguredError(LLMError):
    """No usable API key (missing or the .env.example placeholder): the chatbot is off."""
