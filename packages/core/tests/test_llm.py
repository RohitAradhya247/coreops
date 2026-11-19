"""The LLM wrapper: key refusal, request shape, parsing, pricing and per-call logging."""

import re
import uuid
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from structlog.testing import capture_logs

from coreops_core.llm import (
    PRICES,
    AnthropicProvider,
    CallContext,
    CallRecord,
    Document,
    LLMClient,
    LLMNotConfiguredError,
    LLMRequest,
    LLMTimeoutError,
    Message,
    Scripted,
    ScriptedProvider,
    Usage,
    cost_usd,
    usable_api_key,
)
from coreops_core.llm.anthropic_provider import build_params, parse_response
from coreops_core.llm.pricing import UnknownModelError
from coreops_core.secrets import PLACEHOLDERS

ENV_EXAMPLE = Path(__file__).resolve().parents[3] / ".env.example"
CTX = CallContext(request_id=uuid.uuid4(), user_id=uuid.uuid4(), role="analyst")


def request(**overrides: Any) -> LLMRequest:
    values: dict[str, Any] = {
        "feature": "chat.sql",
        "model": "claude-opus-5-5",
        "system": "You write SQL.",
        "messages": [Message("user", "How many orders?")],
        "context": CTX,
    }
    values.update(overrides)
    return LLMRequest(**values)


class ListRecorder:
    def __init__(self) -> None:
        self.calls: list[CallRecord] = []

    def record(self, call: CallRecord) -> None:
        self.calls.append(call)


@pytest.mark.parametrize("key", ["", "   ", None, "change-me", *PLACEHOLDERS.values()])
def test_placeholder_or_missing_key_turns_the_chatbot_off(key: str | None) -> None:
    with pytest.raises(LLMNotConfiguredError):
        usable_api_key(key)
    with pytest.raises(LLMNotConfiguredError):
        AnthropicProvider(key)


def test_a_real_looking_key_is_accepted_and_never_in_the_error_text() -> None:
    assert usable_api_key(" sk-ant-test-123 ") == "sk-ant-test-123"
    with pytest.raises(LLMNotConfiguredError) as excinfo:
        usable_api_key("change-me")
    assert "change-me" not in str(excinfo.value)


def test_structured_request_sets_effort_and_schema_and_caches_the_system_prompt() -> None:
    schema = {"type": "object", "properties": {}, "additionalProperties": False}
    params = build_params(request(json_schema=schema, effort="low"))
    assert params["output_config"] == {
        "effort": "low",
        "format": {"type": "json_schema", "schema": schema},
    }
    assert params["system"][0]["cache_control"] == {"type": "ephemeral"}
    # No sampling parameters, no forced tool choice, thinking left to the model's default.
    for absent in ("temperature", "top_p", "top_k", "tool_choice", "tools", "thinking"):
        assert absent not in params


def test_documents_go_before_the_question_with_citations_enabled() -> None:
    params = build_params(
        request(
            feature="chat.answer",
            documents=[Document("Refund policy > Eligibility", "Refunds within 7 days.", "ctx")],
        )
    )
    content = params["messages"][-1]["content"]
    assert content[0]["type"] == "document"
    assert content[0]["citations"] == {"enabled": True}
    assert content[0]["source"]["data"] == "Refunds within 7 days."
    assert content[0]["context"] == "ctx"
    assert content[-1] == {"type": "text", "text": "How many orders?"}


def fake_response(blocks: list[Any], stop: str = "end_turn") -> Any:
    usage = SimpleNamespace(
        input_tokens=1000,
        output_tokens=200,
        cache_creation_input_tokens=0,
        cache_read_input_tokens=500,
    )
    return SimpleNamespace(content=blocks, stop_reason=stop, model="claude-opus-5-5", usage=usage)


def test_parse_collects_text_citations_and_usage_and_skips_thinking() -> None:
    cite = SimpleNamespace(document_index=0, cited_text="Refunds within 7 days.")
    blocks = [
        SimpleNamespace(type="thinking", thinking=""),
        SimpleNamespace(type="text", text="You can get a refund ", citations=None),
        SimpleNamespace(type="text", text="within 7 days.", citations=[cite]),
    ]
    reply = parse_response(request(), fake_response(blocks))
    assert reply.text == "You can get a refund within 7 days."
    assert [(c.document_index, c.answer_text) for c in reply.citations] == [(0, "within 7 days.")]
    assert reply.usage == Usage(1000, 200, 0, 500)


def test_parse_reads_structured_json() -> None:
    blocks = [SimpleNamespace(type="text", text='{"route": "sql"}', citations=None)]
    reply = parse_response(request(json_schema={"type": "object"}), fake_response(blocks))
    assert reply.json_value == {"route": "sql"}


def test_cost_uses_the_price_table() -> None:
    usage = Usage(input_tokens=1_000_000, output_tokens=100_000, cache_read_input_tokens=1_000_000)
    assert cost_usd("claude-opus-5-5", usage) == Decimal("6.200000")  # 4 + 2 + 0.20
    with pytest.raises(UnknownModelError):
        cost_usd("claude-unknown", usage)


def test_a_haiku_prompt_over_100k_tokens_is_logged_as_an_error() -> None:
    at_limit = Usage(input_tokens=60_000, cache_read_input_tokens=40_000)
    over = Usage(input_tokens=60_000, cache_creation_input_tokens=1, cache_read_input_tokens=40_000)
    with capture_logs() as logs:
        cost_usd("claude-haiku-5-5", at_limit)
        cost_usd("claude-opus-5-5", Usage(input_tokens=500_000))  # one rate on Opus
    assert not [e for e in logs if e["log_level"] == "error"]
    with capture_logs() as logs:
        cost = cost_usd("claude-haiku-5-5", over)
    [event] = logs
    assert event["event"] == "llm_long_prompt_unpriced" and event["log_level"] == "error"
    assert event["prompt_tokens"] == 100_001 and event["priced_up_to"] == 100_000
    assert cost == Decimal("0.006400")  # still recorded, at the listed rate (a lower bound)


def test_every_model_named_in_env_example_has_a_price() -> None:
    models = re.findall(r"^LLM_MODEL_\w+=(\S+)$", ENV_EXAMPLE.read_text(), re.MULTILINE)
    assert models and set(models) <= PRICES.keys()


def test_client_records_every_call_with_its_cost() -> None:
    recorder = ListRecorder()
    provider = ScriptedProvider(lambda r: Scripted(json={"sql": "select 1"}))
    result = LLMClient(provider, recorder).complete(request())
    assert result.json == {"sql": "select 1"}
    [call] = recorder.calls
    assert call.status == "ok" and call.provider == "scripted"
    assert call.request.context.user_id == CTX.user_id
    assert call.cost_usd == result.cost_usd > 0


def test_client_records_timeouts_and_refusals_too() -> None:
    recorder = ListRecorder()
    timeout = ScriptedProvider(lambda r: Scripted(error=LLMTimeoutError("slow")))
    with pytest.raises(LLMTimeoutError):
        LLMClient(timeout, recorder).complete(request())
    refusal = ScriptedProvider(lambda r: Scripted(text="", stop_reason="refusal"))
    assert LLMClient(refusal, recorder).complete(request()).refused
    assert [c.status for c in recorder.calls] == ["timeout", "refusal"]


def test_an_unpriced_model_is_refused_before_any_call() -> None:
    provider = ScriptedProvider(lambda r: Scripted(text="x"))
    with pytest.raises(UnknownModelError):
        LLMClient(provider).complete(request(model="claude-unknown"))
    assert provider.requests == []
