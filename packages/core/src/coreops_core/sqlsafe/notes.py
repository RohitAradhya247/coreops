"""What a checked query applied, told by code, not by the model (plan sections 3 and 8).

- `rule_notes`: which data rule the views it read apply, and whether its date bounds run past
  the maturity cut or outside the core window. Dates always come from chat.meta_as_of.
- `filters_applied`: the simple WHERE predicates in plain words ("Customer state: SP").
"""

from dataclasses import dataclass
from datetime import date

from sqlglot import exp

from coreops_core.chat_access import VIEWS_BY_NAME, Rule
from coreops_core.sqlsafe.checker import CheckedQuery

DATE_COLUMNS = frozenset({"purchase_date", "date_day"})
LABELS = {
    "customer_state": "Customer state",
    "seller_state": "Seller state",
    "category_en": "Category",
    "order_status": "Order status",
    "review_score": "Review score",
    "route": "Route",
    "purchase_date": "Purchased",
    "date_day": "Purchased",
    "seller_id": "Seller",
    "order_id": "Order",
    "customer_unique_id": "Customer",
}


@dataclass(frozen=True)
class Rules:
    """The rules in force, read from chat.meta_as_of at request time."""

    as_of_date: date
    core_window_start: date
    outcome_maturity_days: int
    outcome_mature_through: date


@dataclass(frozen=True)
class RuleNote:
    code: (
        str  # core_window | mature_only | clipped_maturity | clipped_core_end | clipped_core_start
    )
    text: str


def fmt(day: date) -> str:
    return f"{day.day} {day:%b %Y}"


def _literal_date(node: exp.Expression) -> date | None:
    """A date written as '2018-01-01', DATE '2018-01-01' or CAST('...' AS DATE)."""
    if isinstance(node, exp.Cast):
        node = node.this
    if isinstance(node, exp.Literal) and node.is_string:
        try:
            return date.fromisoformat(node.name[:10])
        except ValueError:
            return None
    return None


def date_bounds(query: CheckedQuery) -> tuple[date | None, date | None]:
    """The lowest lower bound and highest upper bound compared with a purchase date column."""
    lows: list[date] = []
    highs: list[date] = []
    for node in query.tree.walk():
        if isinstance(node, exp.Between) and _is_date_column(node.this):
            low, high = _literal_date(node.args["low"]), _literal_date(node.args["high"])
            lows += [low] if low else []
            highs += [high] if high else []
        elif isinstance(node, exp.GT | exp.GTE | exp.LT | exp.LTE | exp.EQ):
            column, value, flipped = _column_and_value(node)
            if column is None or value is None:
                continue
            upper = isinstance(node, exp.LT | exp.LTE) != flipped
            if isinstance(node, exp.EQ):
                lows.append(value)
                highs.append(value)
            elif upper:
                highs.append(value)
            else:
                lows.append(value)
    return (min(lows) if lows else None, max(highs) if highs else None)


def _is_date_column(node: exp.Expression) -> bool:
    return isinstance(node, exp.Column) and node.name in DATE_COLUMNS


def _column_and_value(node: exp.Binary) -> tuple[exp.Column | None, date | None, bool]:
    left, right = node.this, node.expression
    if _is_date_column(left):
        assert isinstance(left, exp.Column)
        return left, _literal_date(right), False
    if _is_date_column(right):
        assert isinstance(right, exp.Column)
        return right, _literal_date(left), True
    return None, None, False


def rule_notes(query: CheckedQuery, rules: Rules) -> list[RuleNote]:
    kinds = {VIEWS_BY_NAME[v].rule for v in query.views}
    notes: list[RuleNote] = []
    core_end = rules.as_of_date
    if Rule.SALES in kinds:
        notes.append(
            RuleNote(
                "core_window",
                f"Core window: orders placed {fmt(rules.core_window_start)} to {fmt(core_end)}.",
            )
        )
    if Rule.OUTCOME in kinds:
        notes.append(
            RuleNote(
                "mature_only",
                f"Mature orders only: placed up to {fmt(rules.outcome_mature_through)} "
                f"({rules.outcome_maturity_days}-day maturity).",
            )
        )
    low, high = date_bounds(query)
    if Rule.OUTCOME in kinds and high and high > rules.outcome_mature_through:
        notes.append(
            RuleNote(
                "clipped_maturity",
                f"Counted to {fmt(rules.outcome_mature_through)}: later orders haven't had time "
                "to be delivered and reviewed.",
            )
        )
    elif high and high > core_end:
        notes.append(RuleNote("clipped_core_end", f"Counted to {fmt(core_end)}, the as-of date."))
    if low and low < rules.core_window_start:
        notes.append(
            RuleNote(
                "clipped_core_start",
                f"Counted from {fmt(rules.core_window_start)}: earlier orders are outside "
                "the core window.",
            )
        )
    return notes


def filters_applied(query: CheckedQuery) -> list[str]:
    """Plain-words labels for the WHERE predicates of every SELECT in the query."""
    labels: list[str] = []
    for select in query.tree.find_all(exp.Select):
        where = select.args.get("where")
        if where is None:
            continue
        for predicate in _conjuncts(where.this):
            label = _label(predicate)
            if label not in labels:
                labels.append(label)
    return labels


def _conjuncts(node: exp.Expression) -> list[exp.Expression]:
    if isinstance(node, exp.And):
        return _conjuncts(node.this) + _conjuncts(node.expression)
    if isinstance(node, exp.Paren):
        return _conjuncts(node.this)
    return [node]


def _value(node: exp.Expression) -> str:
    day = _literal_date(node)
    if day:
        return fmt(day)
    return node.name if isinstance(node, exp.Literal) else node.sql("postgres")


def _label(node: exp.Expression) -> str:
    column = node.this if isinstance(node, exp.Binary | exp.In | exp.Between) else None
    name = column.name if isinstance(column, exp.Column) else None
    if name in LABELS:
        title = LABELS[name]
        if isinstance(node, exp.EQ):
            return f"{title}: {_value(node.expression)}"
        if isinstance(node, exp.In):
            return f"{title}: " + ", ".join(_value(v) for v in node.expressions)
        if isinstance(node, exp.Between):
            return f"{title}: {_value(node.args['low'])} to {_value(node.args['high'])}"
        symbol = {exp.GT: "after", exp.GTE: "from", exp.LT: "before", exp.LTE: "up to"}
        for kind, word in symbol.items():
            if isinstance(node, kind):
                return f"{title}: {word} {_value(node.expression)}"
    return node.sql("postgres")
