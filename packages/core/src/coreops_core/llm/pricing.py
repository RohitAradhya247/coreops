"""USD prices per million tokens, one table for every cost figure (docs/plans/phase-4.md, sec. 7).

Source: Anthropic's pricing page. First copied from the claude-api skill's model table (cached
2026-11-03); every figure below, including Haiku 5.5's cache-read rate (0.1x input), was then
verified by Rohit against the pricing page on PRICES_CHECKED_ON. Cache writes use the 5-minute
TTL rate (1.25x input); cache reads are the listed rate.

Haiku 5.5's listed price is for prompts up to 100K tokens; longer prompts are billed at a higher
rate that is not in this table. Every chatbot prompt is far below that, so a longer one is a bug
or an unexpected use: `cost_usd` logs it at error level (`llm_long_prompt_unpriced`) and records
the cost at the listed rate, which is then a lower bound. It logs rather than raises because the
call has already been made and billed by then, and raising would lose its llm_calls row.

A model missing from this table can't be called: `cost_usd` raises, and a test checks every
configured default has a price.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import structlog

from coreops_core.llm.types import Usage

log = structlog.get_logger(__name__)

PRICES_CHECKED_ON = date(2026, 11, 19)
MILLION = Decimal(1_000_000)


@dataclass(frozen=True)
class Price:
    input: Decimal
    output: Decimal
    cache_read: Decimal
    # Prompts (input + cache write + cache read tokens) above this are billed at a rate not in
    # the table. None: one rate for every prompt length.
    long_prompt_over: int | None = None

    @property
    def cache_write(self) -> Decimal:
        return self.input * Decimal("1.25")


PRICES: dict[str, Price] = {
    "claude-opus-5-5": Price(Decimal("4.00"), Decimal("20.00"), Decimal("0.20")),
    "claude-sonnet-5-5": Price(Decimal("2.00"), Decimal("10.00"), Decimal("0.10")),
    "claude-haiku-5-5": Price(
        Decimal("0.10"), Decimal("0.50"), Decimal("0.01"), long_prompt_over=100_000
    ),
}


class UnknownModelError(KeyError):
    """No price for this model, so its cost can't be tracked: refuse to use it."""


def price_for(model: str) -> Price:
    try:
        return PRICES[model]
    except KeyError as exc:
        raise UnknownModelError(model) from exc


def cost_usd(model: str, usage: Usage) -> Decimal:
    """Cost of one call, rounded to the micro-dollar (app.llm_calls.cost_usd is numeric(12,6))."""
    price = price_for(model)
    prompt_tokens = (
        usage.input_tokens + usage.cache_creation_input_tokens + usage.cache_read_input_tokens
    )
    if price.long_prompt_over is not None and prompt_tokens > price.long_prompt_over:
        log.error(
            "llm_long_prompt_unpriced",
            model=model,
            prompt_tokens=prompt_tokens,
            priced_up_to=price.long_prompt_over,
            note="cost recorded at the listed rate; the real cost is higher",
        )
    total = (
        usage.input_tokens * price.input
        + usage.output_tokens * price.output
        + usage.cache_creation_input_tokens * price.cache_write
        + usage.cache_read_input_tokens * price.cache_read
    ) / MILLION
    return total.quantize(Decimal("0.000001"))
