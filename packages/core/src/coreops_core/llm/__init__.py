"""LLM provider wrapper: one interface for every LLM call in CoreOps (plan section 7).

    client = LLMClient(AnthropicProvider(api_key), recorder)
    result = client.complete(LLMRequest(feature="chat.sql", model=..., system=..., ...))

Every call is priced (pricing.py) and handed to the recorder (the API writes app.llm_calls), so
Phase 5's cost tracking reads one table. The provider is swappable: AnthropicProvider for real
calls, ScriptedProvider for tests and the CI end-to-end run.
"""

from coreops_core.llm.anthropic_provider import AnthropicProvider, ProviderReply, usable_api_key
from coreops_core.llm.client import CallRecord, LLMClient, NullRecorder, Provider, Recorder
from coreops_core.llm.pricing import PRICES, cost_usd, price_for
from coreops_core.llm.scripted import Scripted, ScriptedProvider
from coreops_core.llm.types import (
    CallContext,
    Citation,
    Document,
    LLMError,
    LLMNotConfiguredError,
    LLMRequest,
    LLMResult,
    LLMTimeoutError,
    LLMUnavailableError,
    Message,
    Usage,
)

__all__ = [
    "PRICES",
    "AnthropicProvider",
    "CallContext",
    "CallRecord",
    "Citation",
    "Document",
    "LLMClient",
    "LLMError",
    "LLMNotConfiguredError",
    "LLMRequest",
    "LLMResult",
    "LLMTimeoutError",
    "LLMUnavailableError",
    "Message",
    "NullRecorder",
    "Provider",
    "ProviderReply",
    "Recorder",
    "Scripted",
    "ScriptedProvider",
    "Usage",
    "cost_usd",
    "price_for",
    "usable_api_key",
]
