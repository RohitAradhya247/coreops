"""API shapes for the chatbot (plan section 8)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Route = Literal["sql", "docs", "both", "refuse", "clarify"]
ColumnKind = Literal["money", "rate", "count", "date", "number", "text"]


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    conversation_id: uuid.UUID | None = Field(
        default=None, description="Continue one of your own conversations; omit to start one."
    )


class ResultColumn(BaseModel):
    name: str
    kind: ColumnKind


class Source(BaseModel):
    slug: str
    title: str = Field(description="Document title")
    section: str = Field(description="Heading path, e.g. 'Refund and returns policy > Timing'")
    anchor: str
    quote: str = Field(description="The cited passage, or the start of the section")


class RuleApplied(BaseModel):
    code: str
    text: str


class ChatAnswer(BaseModel):
    """One answered question. `answer` is plain text: render it as text, never as HTML."""

    request_id: uuid.UUID
    conversation_id: uuid.UUID
    status: Literal["answered", "refused", "clarify", "sql_rejected", "failed"]
    route: Route | None
    refusal_kind: str | None = None
    answer: str
    sql: str | None = Field(default=None, description="The SQL that ran, as checked")
    views: list[str] = Field(default_factory=list)
    columns: list[ResultColumn] = Field(default_factory=list)
    rows: list[list[str | int | float | bool | None]] = Field(
        default_factory=list, description="Money and decimals as exact strings"
    )
    row_count: int | None = None
    truncated: bool = False
    n_columns: list[str] = Field(default_factory=list, description="Columns holding an n")
    rules_applied: list[RuleApplied] = Field(default_factory=list)
    filters_applied: list[str] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    test_mode: bool = Field(default=False, description="Scripted answers (CI end-to-end only)")


class HistoryTurn(BaseModel):
    occurred_at: datetime
    conversation_id: uuid.UUID
    question: str
    status: str
    route: str | None
    answer: str | None


class History(BaseModel):
    data: list[HistoryTurn]


class DocumentSection(BaseModel):
    anchor: str
    section: str
    text: str


class DocumentPage(BaseModel):
    slug: str
    title: str
    version: str
    synthetic: bool
    sections: list[DocumentSection]


class DocumentSummary(BaseModel):
    slug: str
    title: str
    version: str
    synthetic: bool


class DocumentList(BaseModel):
    data: list[DocumentSummary]
