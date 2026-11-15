"""A provider that replays scripted replies: for tests and the CI end-to-end run only.

It never calls a network. `script` maps each request to a reply; every request is kept in
`requests` so tests can assert what was sent (for example that the SQL writer never saw a
review comment). Token counts are made up from text length so cost logging is exercised.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from coreops_core.llm.anthropic_provider import ProviderReply
from coreops_core.llm.types import Citation, LLMError, LLMRequest, Usage


@dataclass
class Scripted:
    """One scripted reply. Raise `error` instead, if set."""

    text: str = ""
    json: dict[str, Any] | None = None
    citations: list[Citation] = field(default_factory=list)
    stop_reason: str = "end_turn"
    error: LLMError | None = None


class ScriptedProvider:
    name = "scripted"

    def __init__(self, script: Callable[[LLMRequest], Scripted]) -> None:
        self.script = script
        self.requests: list[LLMRequest] = []

    def call(self, request: LLMRequest) -> ProviderReply:
        self.requests.append(request)
        reply = self.script(request)
        if reply.error is not None:
            raise reply.error
        prompt_chars = len(request.system) + sum(len(m.text) for m in request.messages)
        prompt_chars += sum(len(d.text) for d in request.documents)
        text = reply.text if reply.json is None else _dumps(reply.json)
        return ProviderReply(
            text=text,
            stop_reason=reply.stop_reason,
            model_served=request.model,
            usage=Usage(input_tokens=prompt_chars // 4, output_tokens=max(1, len(text) // 4)),
            citations=reply.citations,
            json_value=reply.json,
            provider_request_id=None,
        )


def _dumps(value: dict[str, Any]) -> str:
    return json.dumps(value)
