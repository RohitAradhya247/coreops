"""Deterministic checks on the answer text before it is shown (plan section 6).

Phase 5 adds an LLM verifier; this is the cheap, exact layer under it:
- every number in the answer must come from the query result, the rules, the question or a
  document the answer cites (allowing rounding, percentages of 0-1 rates, and thousands/millions
  scaling). A number that is only in a document the answer does not cite is unsupported;
- every citation must point at a document that was sent.
Small whole numbers (0 to 10) are allowed without a source, for counts like "the top 5 states" or
"2 states"; that is a known gap, recorded in the Phase 4 report. It does not cover a small number
with a unit ("7 calendar days", "10%", "3 business days"): those are policy or data figures and
need a source like any other number.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from coreops_core.llm import Citation

NUMBER = re.compile(r"(?<![\w.])(-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?)(\s?%)?")
ALWAYS_ALLOWED = {Decimal(n) for n in range(0, 11)}
UNIT = re.compile(
    r"\s?(?:%|percent\b|(?:calendar |business |working )?"
    r"(?:days?|hours?|weeks?|months?|years?|minutes?)\b)",
    re.IGNORECASE,
)
SCALES = (Decimal(1), Decimal(100), Decimal("0.001"), Decimal("0.000001"))


@dataclass
class Grounding:
    numbers_checked: int = 0
    unsupported: list[str] = field(default_factory=list)
    bad_citations: int = 0

    @property
    def ok(self) -> bool:
        return not self.unsupported and self.bad_citations == 0

    def as_json(self) -> dict[str, Any]:
        return {
            "numbers_checked": self.numbers_checked,
            "unsupported": self.unsupported,
            "bad_citations": self.bad_citations,
            "ok": self.ok,
        }


def numbers_in(text: str) -> list[tuple[str, Decimal]]:
    return [(raw, number) for raw, number, _ in _numbers_with_units(text)]


def _numbers_with_units(text: str) -> list[tuple[str, Decimal, bool]]:
    """Each number in the text, its value, and whether a unit (%, days, hours...) follows it."""
    found: list[tuple[str, Decimal, bool]] = []
    for match in NUMBER.finditer(text):
        raw = match.group(0).strip()
        try:
            value = Decimal(match.group(1).replace(",", ""))
        except InvalidOperation:
            continue
        has_unit = bool(match.group(2)) or UNIT.match(text, match.end()) is not None
        found.append((raw, value, has_unit))
    return found


def known_values(values: Iterable[Any], texts: Iterable[str]) -> set[Decimal]:
    """Every number the answer may quote: result cells (and parts of dates), numbers in texts."""
    known: set[Decimal] = set()
    for value in values:
        if isinstance(value, bool) or value is None:
            continue
        if isinstance(value, int | float | Decimal):
            known.add(Decimal(str(value)))
        elif isinstance(value, datetime | date):
            known.update(Decimal(p) for p in (value.year, value.month, value.day))
        else:
            known.update(n for _, n in numbers_in(str(value)))
    for text in texts:
        known.update(n for _, n in numbers_in(text))
    return known


def _matches(number: Decimal, value: Decimal) -> bool:
    places = max(0, -number.as_tuple().exponent)  # type: ignore[operator]
    quantum = Decimal(1).scaleb(-places)
    for scale in SCALES:
        scaled = value * scale
        if abs(scaled.quantize(quantum) - number) <= quantum / 2 or scaled == number:
            return True
    return False


def check_answer(
    answer: str, known: set[Decimal], citations: list[Citation], documents: Sequence[str]
) -> Grounding:
    """Check the answer against `known` plus the numbers in the documents it cites.

    `documents` are the texts of the documents sent to the model, in order, so a citation's
    `document_index` points into it.
    """
    result = Grounding()
    cited = {c.document_index for c in citations if 0 <= c.document_index < len(documents)}
    allowed = known | known_values([], (documents[i] for i in sorted(cited)))
    for raw, number, has_unit in _numbers_with_units(answer):
        result.numbers_checked += 1
        if (abs(number) in ALWAYS_ALLOWED and not has_unit) or number in allowed:
            continue
        if not any(_matches(abs(number), abs(v)) for v in allowed):
            result.unsupported.append(raw)
    result.bad_citations = sum(1 for c in citations if c.document_index not in cited)
    return result
