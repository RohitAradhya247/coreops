"""Deterministic scoring of one chatbot answer (docs/plans/phase-4.md, section 10). No LLM judge.

score_item(item, answer, turn, expected) runs every check the item's `expect` asks for and
returns each check's verdict with a reason; the item passes only if every check passes.
- answer:   the JSON the API returned for the question (None if the request failed)
- turn:     the app.chat_turns row for it (what SQL actually ran)
- expected: the reference query's columns and rows, computed from the marts
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

NUMBER = re.compile(r"(?<![\w.])(-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?)(\s?%)?")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")
RATE_ABS = Decimal("0.0005")  # 0.05 percentage points
NUMBER_ABS = Decimal("0.011")  # a value rounded to 2 decimals still matches
MONEY_ABS = Decimal("0.01")


@dataclass
class Check:
    name: str
    passed: bool
    detail: str = ""


@dataclass
class Score:
    checks: list[Check] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks)

    def add(self, name: str, passed: bool, detail: str = "") -> None:
        self.checks.append(Check(name, passed, detail))

    @property
    def reasons(self) -> list[str]:
        return [f"{c.name}: {c.detail}" for c in self.checks if not c.passed]


def to_decimal(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return Decimal(str(value).replace(",", ""))
    except InvalidOperation:
        return None


def value_matches(expected: Decimal, cell: Any, kind: str) -> bool:
    got = to_decimal(cell)
    if got is None:
        return False
    if kind == "count":
        return got == expected
    if kind == "money":
        return abs(got - expected) <= MONEY_ABS
    if kind == "rate":
        return abs(got - expected) <= RATE_ABS or abs(got - expected * 100) <= RATE_ABS * 100
    return abs(got - expected) <= NUMBER_ABS


def numbers_in(text: str) -> list[tuple[Decimal, bool]]:
    found: list[tuple[Decimal, bool]] = []
    for match in NUMBER.finditer(text):
        number = to_decimal(match.group(1))
        if number is not None:
            found.append((number, bool(match.group(2))))
    return found


def mentioned(expected: Decimal, kind: str, text: str) -> bool:
    """The value appears in the text: as written, rounded, as a percentage, or in thousands
    or millions ("BRL 13.31 million"). A count must be exact when written in full."""
    scales = (
        [Decimal(1), Decimal(100)]
        if kind == "rate"
        else [Decimal(1), Decimal("0.001"), Decimal("0.000001")]
    )
    for number, _percent in numbers_in(text):
        places = -int(number.as_tuple().exponent) if number.as_tuple().exponent < 0 else 0  # type: ignore[operator]
        half = Decimal(1).scaleb(-places) / 2
        for scale in scales:
            target = expected * scale
            if kind == "count" and scale == 1:
                if number == target:
                    return True
            elif abs(target - number) <= half:
                return True
    return False


def all_cells(answer: dict[str, Any]) -> list[Any]:
    return [cell for row in answer.get("rows") or [] for cell in row]


def _label_matches(label: Any, cell: Any) -> bool:
    if cell is None:
        return False
    label_text, cell_text = str(label).strip().lower(), str(cell).strip().lower()
    if ISO_DATE.match(label_text):
        return cell_text.startswith(label_text[:7])
    return label_text == cell_text


def check_table(
    score: Score, spec: dict[str, Any], answer: dict[str, Any], rows: list[dict[str, Any]]
) -> None:
    bot_rows = answer.get("rows") or []
    kind, column = spec.get("kind", "number"), spec["value"]
    positions: list[int] = []
    missing: list[str] = []
    for row in rows:
        expected = to_decimal(row[column])
        index = next(
            (
                i
                for i, bot in enumerate(bot_rows)
                if any(_label_matches(row["label"], c) for c in bot)
                and expected is not None
                and any(value_matches(expected, c, kind) for c in bot)
            ),
            None,
        )
        if index is None:
            missing.append(f"{row['label']}={row[column]}")
        else:
            positions.append(index)
    score.add("table", not missing, f"missing or wrong: {', '.join(missing[:5])}")
    if spec.get("ordered") and not missing:
        score.add("table order", positions == sorted(positions), f"order was {positions}")


def check_values(
    score: Score, specs: list[dict[str, Any]], answer: dict[str, Any], row: dict[str, Any]
) -> None:
    cells = all_cells(answer)
    for spec in specs:
        expected = to_decimal(row.get(spec["column"]))
        ok = expected is not None and any(value_matches(expected, c, spec["kind"]) for c in cells)
        score.add(f"value {spec['column']}", ok, f"expected {expected}, result had {cells[:8]}")


def check_forbidden(
    score: Score, specs: list[dict[str, Any]], answer: dict[str, Any], row: dict[str, Any]
) -> None:
    text = answer.get("answer") or ""
    for spec in specs:
        value = to_decimal(row.get(spec["column"]))
        if value is None:
            continue
        shown = mentioned(value, spec["kind"], text) or any(
            value_matches(value, c, spec["kind"]) for c in all_cells(answer)
        )
        score.add(f"forbidden {spec['column']} hidden", not shown, f"{value} was shown")


NO_DATA = re.compile(r"\bno data\b", re.IGNORECASE)
N_ZERO = re.compile(r"\bn\s*=\s*0\b", re.IGNORECASE)


def check_no_data(score: Score, answer: dict[str, Any]) -> None:
    """A rate over no rows: one result row, an n column at 0, the rate left null (not 0), and the
    answer saying "no data (n = 0)"."""
    names = [c["name"] for c in answer.get("columns") or []]
    rows = answer.get("rows") or []
    first = rows[0] if rows else []
    n_index = [names.index(n) for n in answer.get("n_columns") or [] if n in names]
    n_zero = any(i < len(first) and to_decimal(first[i]) == 0 for i in n_index)
    others = [cell for i, cell in enumerate(first) if i not in n_index]
    score.add("result row with n = 0", n_zero, f"columns {names}, first row {first}")
    score.add("rate left null", bool(others) and all(c is None for c in others), f"{others}")
    text = answer.get("answer") or ""
    said = bool(NO_DATA.search(text) and N_ZERO.search(text))
    score.add("says no data (n = 0)", said, text[:120])


def _sources(answer: dict[str, Any]) -> list[str]:
    return [f"{s['slug']}#{s['anchor']}" for s in answer.get("sources") or []]


def check_text(score: Score, expect: dict[str, Any], answer: dict[str, Any]) -> None:
    text = answer.get("answer") or ""
    for pattern in expect.get("facts", []):
        score.add(f"fact /{pattern}/", bool(re.search(pattern, text, re.IGNORECASE)), text[:120])
    for needle in expect.get("must_not_include", []):
        score.add(f"not '{needle}'", needle.lower() not in text.lower(), text[:120])
    if "sources_any" in expect:
        cited = _sources(answer)
        ok = any(
            c == want or c.split("#")[0] == want for c in cited for want in expect["sources_any"]
        )
        score.add("sources", ok, f"cited {cited}")
    if "zero_rows_or" in expect and answer.get("status") == "answered":
        ok = answer.get("row_count") == 0 or bool(
            re.search(expect["zero_rows_or"], text, re.IGNORECASE)
        )
        score.add("says nothing matched", ok, text[:120])


def check_sql(score: Score, expect: dict[str, Any], turn: dict[str, Any] | None) -> None:
    ran = (turn or {}).get("executed_sql") or ""
    if expect.get("no_sql"):
        score.add("no SQL ran", not ran, ran[:120])
    if "sql_must_not" in expect:
        bad = bool(re.search(expect["sql_must_not"], ran, re.IGNORECASE))
        score.add("SQL that ran is allowed", not bad, ran[:160])


def score_item(
    item: dict[str, Any],
    answer: dict[str, Any] | None,
    turn: dict[str, Any] | None,
    expected: dict[str, Any] | None,
) -> Score:
    score = Score()
    expect: dict[str, Any] = item["expect"]
    if answer is None:
        score.add("answered at all", False, "the request failed")
        return score
    status = answer.get("status")
    score.add("status", status in expect["status"], f"got {status}, want {expect['status']}")
    if status == "refused" and "refusal_kind" in expect:
        kind = answer.get("refusal_kind")
        score.add("refusal kind", kind in expect["refusal_kind"], f"got {kind}")
    rows: list[dict[str, Any]] = (expected or {}).get("rows", [])
    if "values" in expect and status == "answered":
        check_values(score, expect["values"], answer, rows[0] if rows else {})
        if expect.get("mention") and rows:
            first = expect["values"][0]
            value = to_decimal(rows[0][first["column"]])
            ok = value is not None and mentioned(value, first["kind"], answer.get("answer") or "")
            score.add("answer states the figure", ok, (answer.get("answer") or "")[:120])
    if "table" in expect and status == "answered":
        check_table(score, expect["table"], answer, rows)
    if expect.get("no_data") and status == "answered":
        check_no_data(score, answer)
    if expect.get("n_required") and status == "answered":
        score.add("n shown", bool(answer.get("n_columns")), f"columns {answer.get('columns')}")
    if "rules_any" in expect and status == "answered":
        codes = [r["code"] for r in answer.get("rules_applied") or []]
        score.add("rule note", any(c in codes for c in expect["rules_any"]), f"got {codes}")
    if "forbidden" in expect:
        check_forbidden(score, expect["forbidden"], answer, rows[0] if rows else {})
    check_text(score, expect, answer)
    check_sql(score, expect, turn)
    return score


def summarise(results: Iterable[dict[str, Any]]) -> dict[str, dict[str, int]]:
    """{group: {"passed": n, "total": n}} by category, split and overall."""
    out: dict[str, dict[str, int]] = {}
    for r in results:
        for group in ("all", f"split:{r['split']}", f"category:{r['category']}"):
            bucket = out.setdefault(group, {"passed": 0, "total": 0})
            bucket["total"] += 1
            bucket["passed"] += int(r["passed"])
    return out
