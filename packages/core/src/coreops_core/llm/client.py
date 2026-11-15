"""LLMClient: every LLM call in CoreOps goes through here (docs/plans/phase-4.md, section 7).

It runs the call on a provider, prices it, times it and hands one CallRecord to the recorder,
whether the call succeeded, timed out, failed or was refused. The API's recorder writes it to
app.llm_calls; Phase 5's cost page reads that table.
"""

import time
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

import structlog

from coreops_core.llm.anthropic_provider import ProviderReply
from coreops_core.llm.pricing import cost_usd, price_for
from coreops_core.llm.types import LLMError, LLMRequest, LLMResult, Usage

log = structlog.get_logger(__name__)


class Provider(Protocol):
    name: str

    def call(self, request: LLMRequest) -> ProviderReply: ...


@dataclass(frozen=True)
class CallRecord:
    request: LLMRequest
    provider: str
    model_served: str | None
    usage: Usage
    cost_usd: Decimal
    latency_ms: float
    status: str  # ok | error | timeout | refusal
    stop_reason: str | None
    provider_request_id: str | None


class Recorder(Protocol):
    def record(self, call: CallRecord) -> None: ...


class NullRecorder:
    def record(self, call: CallRecord) -> None:
        return None


class LLMClient:
    def __init__(self, provider: Provider, recorder: Recorder | None = None) -> None:
        self.provider = provider
        self.recorder: Recorder = recorder or NullRecorder()

    def complete(self, request: LLMRequest) -> LLMResult:
        price_for(request.model)  # an unpriced model is refused before any call
        started = time.perf_counter()
        try:
            reply = self.provider.call(request)
        except LLMError as exc:
            latency = _ms_since(started)
            self._record(request, None, Usage(), Decimal(0), latency, exc.status, None, None)
            log.warning(
                "llm_call_failed",
                feature=request.feature,
                model=request.model,
                status=exc.status,
                error=str(exc),
            )
            raise
        latency = _ms_since(started)
        # Priced at the model that served the call; the requested one if that isn't listed.
        priced_model = reply.model_served if _priced(reply.model_served) else request.model
        cost = cost_usd(priced_model, reply.usage)
        status = "refusal" if reply.stop_reason == "refusal" else "ok"
        self._record(
            request,
            reply.model_served,
            reply.usage,
            cost,
            latency,
            status,
            reply.stop_reason,
            reply.provider_request_id,
        )
        log.info(
            "llm_call",
            feature=request.feature,
            model=reply.model_served,
            input_tokens=reply.usage.input_tokens,
            output_tokens=reply.usage.output_tokens,
            cache_read=reply.usage.cache_read_input_tokens,
            cost_usd=str(cost),
            latency_ms=round(latency),
            stop_reason=reply.stop_reason,
        )
        return LLMResult(
            text=reply.text,
            stop_reason=reply.stop_reason,
            model_served=reply.model_served,
            usage=reply.usage,
            cost_usd=cost,
            latency_ms=latency,
            citations=reply.citations,
            json=reply.json_value,
            provider_request_id=reply.provider_request_id,
        )

    def _record(
        self,
        request: LLMRequest,
        model_served: str | None,
        usage: Usage,
        cost: Decimal,
        latency_ms: float,
        status: str,
        stop_reason: str | None,
        provider_request_id: str | None,
    ) -> None:
        self.recorder.record(
            CallRecord(
                request=request,
                provider=self.provider.name,
                model_served=model_served,
                usage=usage,
                cost_usd=cost,
                latency_ms=latency_ms,
                status=status,
                stop_reason=stop_reason,
                provider_request_id=provider_request_id,
            )
        )


def _ms_since(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 1)


def _priced(model: str) -> bool:
    try:
        price_for(model)
    except KeyError:
        return False
    return True
