"""The Anthropic provider: one Messages API call per LLMRequest (docs/plans/phase-4.md, sec. 7).

- Thinking is left at the model's default (adaptive on Opus 5.5, which can't turn it off);
  depth is set with `output_config.effort`.
- Structured output (router, SQL writer) uses `output_config.format`; these models reject a
  forced `tool_choice`.
- The answer step sends documents with citations enabled and gets plain text back (citations
  can't be combined with `output_config.format`).
- The system prompt is marked for prompt caching; cache tokens are reported in Usage.
- Timeouts and retries: the SDK's own (30 s per attempt, 2 retries on 408/409/429/5xx and
  connection errors). No server-side refusal fallback (approved 2026-11-15): a refusal comes
  back as stop_reason "refusal" and the caller shows a fixed message.
"""

import json
from typing import Any

import anthropic

from coreops_core.llm.types import (
    Citation,
    LLMError,
    LLMNotConfiguredError,
    LLMRequest,
    LLMTimeoutError,
    LLMUnavailableError,
    Usage,
)
from coreops_core.secrets import PLACEHOLDERS

DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_MAX_RETRIES = 2


class ProviderReply:
    """What a provider returns; LLMClient adds cost and latency."""

    def __init__(
        self,
        *,
        text: str,
        stop_reason: str | None,
        model_served: str,
        usage: Usage,
        citations: list[Citation] | None = None,
        json_value: dict[str, Any] | None = None,
        provider_request_id: str | None = None,
    ) -> None:
        self.text = text
        self.stop_reason = stop_reason
        self.model_served = model_served
        self.usage = usage
        self.citations = citations or []
        self.json_value = json_value
        self.provider_request_id = provider_request_id


def usable_api_key(key: str | None) -> str:
    """The key, or LLMNotConfiguredError if it is blank or any .env.example placeholder.

    Unlike the other secrets, ALLOW_PLACEHOLDER_SECRETS does not override this: a placeholder
    key can never reach Anthropic, it only turns the chatbot off.
    """
    value = (key or "").strip()
    if not value or value in set(PLACEHOLDERS.values()) or value == "change-me":
        raise LLMNotConfiguredError("ANTHROPIC_API_KEY is not set (or is the placeholder)")
    return value


class AnthropicProvider:
    name = "anthropic"

    def __init__(
        self,
        api_key: str | None,
        *,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        max_retries: int = DEFAULT_MAX_RETRIES,
    ) -> None:
        self._client = anthropic.Anthropic(
            api_key=usable_api_key(api_key), timeout=timeout_seconds, max_retries=max_retries
        )

    def call(self, request: LLMRequest) -> ProviderReply:
        try:
            response = self._client.messages.create(**build_params(request))
        except anthropic.APITimeoutError as exc:
            raise LLMTimeoutError("the model took too long to answer") from exc
        except (
            anthropic.APIConnectionError,
            anthropic.RateLimitError,
            anthropic.InternalServerError,
            anthropic.AuthenticationError,
            anthropic.PermissionDeniedError,
        ) as exc:
            raise LLMUnavailableError(type(exc).__name__) from exc
        except anthropic.APIStatusError as exc:
            raise LLMError(f"{type(exc).__name__} ({exc.status_code})") from exc
        return parse_response(request, response)


def build_params(request: LLMRequest) -> dict[str, Any]:
    output_config: dict[str, Any] = {"effort": request.effort}
    if request.json_schema is not None:
        output_config["format"] = {"type": "json_schema", "schema": request.json_schema}
    return {
        "model": request.model,
        "max_tokens": request.max_tokens,
        "system": [
            {"type": "text", "text": request.system, "cache_control": {"type": "ephemeral"}}
        ],
        "messages": build_messages(request),
        "output_config": output_config,
    }


def build_messages(request: LLMRequest) -> list[dict[str, Any]]:
    """Plain messages; documents go before the text of the last user message."""
    out: list[dict[str, Any]] = [{"role": m.role, "content": m.text} for m in request.messages]
    if request.documents:
        last = out[-1]
        if last["role"] != "user":
            raise ValueError("documents must be attached to a user message")
        blocks: list[dict[str, Any]] = [
            {
                "type": "document",
                "source": {"type": "text", "media_type": "text/plain", "data": d.text},
                "title": d.title,
                **({"context": d.context} if d.context else {}),
                "citations": {"enabled": True},
            }
            for d in request.documents
        ]
        last["content"] = [*blocks, {"type": "text", "text": last["content"]}]
    return out


def parse_response(request: LLMRequest, response: Any) -> ProviderReply:
    texts: list[str] = []
    citations: list[Citation] = []
    for block in response.content:
        if block.type != "text":
            continue  # thinking blocks: not shown, not stored
        texts.append(block.text)
        for c in block.citations or []:
            index = getattr(c, "document_index", None)
            if index is not None:
                citations.append(Citation(int(index), str(c.cited_text), block.text))
    text = "".join(texts)
    json_value: dict[str, Any] | None = None
    if request.json_schema is not None and response.stop_reason == "end_turn":
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LLMError("structured output was not valid JSON") from exc
        json_value = parsed if isinstance(parsed, dict) else None
    u = response.usage
    usage = Usage(
        input_tokens=u.input_tokens or 0,
        output_tokens=u.output_tokens or 0,
        cache_creation_input_tokens=u.cache_creation_input_tokens or 0,
        cache_read_input_tokens=u.cache_read_input_tokens or 0,
    )
    return ProviderReply(
        text=text,
        stop_reason=response.stop_reason,
        model_served=response.model,
        usage=usage,
        citations=citations,
        json_value=json_value,
        provider_request_id=getattr(response, "_request_id", None),
    )
