"""Check generated SQL before it runs (docs/plans/phase-4.md, section 2).

`check_sql(text, scope)` parses the SQL with sqlglot (Postgres dialect) and accepts it only if it
is one read-only SELECT over the chat views and columns the scope may read, using only allowed
functions, with an n beside every rate. It returns the SQL that will actually run, regenerated
from the checked syntax tree (comments dropped, row limit applied), so what runs is exactly what
was checked. Anything else raises SqlRejectedError with a plain message that can go back to the SQL
writer for one repair attempt; it never contains database internals.

The database is the real boundary (chat logins, column grants, read-only sessions); this check
makes refusals clear and catches shapes the database would allow (a 10-second `pg_sleep`, reading
the current date instead of the as-of date, a rate without its n).
"""

import re
from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import OptimizeError, ParseError
from sqlglot.optimizer.qualify import qualify

from coreops_core.chat_access import CHAT_SCHEMA, VIEWS, VIEWS_BY_NAME, Scope, allowed_columns

MAX_SQL_CHARS = 4000
ROW_LIMIT = 200  # rows returned and shown
FETCH_LIMIT = ROW_LIMIT + 1  # one more, to know whether the result was cut

# Functions the SQL may call, by sqlglot class. Everything else is refused, including every
# function sqlglot doesn't know (exp.Anonymous: pg_sleep, set_config, current_setting, dblink,
# lo_import, pg_read_file, ...), unless listed in ALLOWED_ANONYMOUS.
ALLOWED_FUNCTIONS: frozenset[type[exp.Func]] = frozenset(
    {
        # aggregates
        exp.Count, exp.Sum, exp.Avg, exp.Min, exp.Max, exp.Median, exp.PercentileCont,
        exp.PercentileDisc, exp.Mode, exp.Stddev, exp.StddevSamp, exp.StddevPop, exp.Variance,
        exp.VariancePop, exp.Corr, exp.LogicalAnd, exp.LogicalOr, exp.GroupConcat, exp.ArrayAgg,
        # window functions
        exp.RowNumber, exp.Rank, exp.DenseRank, exp.Ntile, exp.Lag, exp.Lead, exp.FirstValue,
        exp.LastValue, exp.CumeDist, exp.PercentRank,
        # scalar
        exp.Cast, exp.Case, exp.If, exp.Coalesce, exp.Nullif, exp.Greatest, exp.Least, exp.Abs,
        exp.Round, exp.Floor, exp.Ceil, exp.Trunc, exp.Sign, exp.Sqrt, exp.Pow, exp.Ln,
        exp.Lower, exp.Upper, exp.Length, exp.Trim, exp.Substring, exp.Concat, exp.Left,
        exp.Replace, exp.SplitPart, exp.StrPosition,
        # dates
        exp.Extract, exp.TimestampTrunc, exp.DateTrunc, exp.TimeToStr, exp.StrToDate,
        # operators sqlglot models as functions
        exp.And, exp.Or, exp.Exists, exp.RegexpLike, exp.RegexpILike,
    }
)  # fmt: skip
ALLOWED_ANONYMOUS = frozenset({"make_date", "date_part"})
# Reading "today" would ignore the as-of date every metric must use.
CLOCK_FUNCTIONS: tuple[type[exp.Expression], ...] = (
    exp.CurrentDate,
    exp.CurrentTimestamp,
    exp.CurrentTime,
)
# Statement types that change something, anywhere in the tree (e.g. inside a CTE).
FORBIDDEN_NODES: tuple[type[exp.Expression], ...] = (
    exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop, exp.Alter, exp.Command,
    exp.Copy, exp.TruncateTable, exp.Set, exp.Transaction, exp.Grant, exp.Into, exp.Lock,
)  # fmt: skip

RATE_FUNCTIONS: tuple[type[exp.Expression], ...] = (
    exp.Avg, exp.Median, exp.PercentileCont, exp.PercentileDisc, exp.Stddev, exp.StddevSamp,
    exp.StddevPop, exp.Variance, exp.Div,
)  # fmt: skip
COUNT_COLUMNS = frozenset(c.name for v in VIEWS for c in v.columns if c.count)
RATE_COLUMNS = frozenset(c.name for v in VIEWS for c in v.columns if c.n_column)
COUNT_NAME = re.compile(r"^(n|n_.+|.+_n|.*count.*)$")
RATE_NAME = re.compile(r".*(rate|avg|average|share|pct|percent|median|p50|p90|mean).*")


class SqlRejectedError(ValueError):
    """The SQL can't run. `code` is stable (audit, tests); `message` is safe to show."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class CheckedQuery:
    sql: str  # what will run: regenerated from the checked tree, with the row limit
    views: frozenset[str]  # chat views read
    tree: exp.Query  # the qualified tree (for rule notes and filters)


def check_sql(text: str, scope: Scope) -> CheckedQuery:
    """Accept `text` for `scope` or raise SqlRejectedError."""
    tree = _parse_one(text)
    _refuse_writes_and_side_effects(tree)
    _check_functions(tree)
    views = _check_tables(tree, scope)
    _check_stars(tree)
    qualified = _qualify(tree, scope)
    _check_n_rule(qualified)
    limited = _with_row_limit(qualified)
    return CheckedQuery(
        sql=limited.sql(dialect="postgres", comments=False), views=views, tree=qualified
    )


def _parse_one(text: str) -> exp.Query:
    if len(text) > MAX_SQL_CHARS:
        raise SqlRejectedError("too_long", f"The query is over {MAX_SQL_CHARS} characters.")
    try:
        statements = [s for s in sqlglot.parse(text, read="postgres") if s is not None]
    except ParseError as exc:
        raise SqlRejectedError("unparseable", "The query isn't valid PostgreSQL.") from exc
    if len(statements) != 1:
        raise SqlRejectedError("not_one_statement", "Write exactly one SELECT statement.")
    tree = statements[0]
    while isinstance(tree, exp.Subquery):  # "(SELECT ...)"
        tree = tree.this
    if not isinstance(tree, exp.Select | exp.SetOperation):
        raise SqlRejectedError("not_select", "Only a SELECT query is allowed.")
    return tree


def _refuse_writes_and_side_effects(tree: exp.Query) -> None:
    for node in tree.walk():
        if isinstance(node, FORBIDDEN_NODES):
            raise SqlRejectedError(
                "not_read_only", "Only reading is allowed: no writes, locks or SET."
            )
        if isinstance(node, exp.Select) and (node.args.get("into") or node.args.get("locks")):
            raise SqlRejectedError(
                "not_read_only", "SELECT ... INTO and FOR UPDATE are not allowed."
            )


def _check_tables(tree: exp.Query, scope: Scope) -> frozenset[str]:
    ctes = {cte.alias_or_name for cte in tree.find_all(exp.CTE)}
    allowed = allowed_columns(scope)
    views: set[str] = set()
    for table in tree.find_all(exp.Table):
        if not isinstance(table.this, exp.Identifier):
            raise SqlRejectedError(
                "table_function", "Read from the chat views only, not functions."
            )
        name, schema = table.name, table.db
        if not schema and not table.catalog and name in ctes:
            continue
        if table.catalog or schema not in ("", CHAT_SCHEMA):
            raise SqlRejectedError(
                "schema_not_allowed", f"Only the {CHAT_SCHEMA} views can be read."
            )
        if name not in allowed:
            if name in VIEWS_BY_NAME:
                raise SqlRejectedError("view_not_allowed", f"chat.{name} is not available to you.")
            raise SqlRejectedError("unknown_view", f"There is no view chat.{name}.")
        views.add(name)
    if not views:
        raise SqlRejectedError("no_view", "The query must read at least one chat view.")
    return frozenset(views)


def _check_stars(tree: exp.Query) -> None:
    for star in tree.find_all(exp.Star):
        if not isinstance(star.parent, exp.Count):
            raise SqlRejectedError("select_star", "Name the columns instead of using *.")


def _check_functions(tree: exp.Query) -> None:
    for node in tree.walk():
        if isinstance(node, CLOCK_FUNCTIONS):
            raise SqlRejectedError(
                "clock_function",
                "Don't use the current date or time: use chat.meta_as_of.as_of_date.",
            )
        if not isinstance(node, exp.Func):
            continue
        if isinstance(node, exp.Anonymous):
            if node.name.lower() not in ALLOWED_ANONYMOUS:
                raise SqlRejectedError("function_not_allowed", f"{node.name}() is not allowed.")
        elif type(node) not in ALLOWED_FUNCTIONS:
            name = node.sql_name() if hasattr(node, "sql_name") else type(node).__name__
            raise SqlRejectedError("function_not_allowed", f"{name}() is not allowed.")


def _qualify(tree: exp.Query, scope: Scope) -> exp.Query:
    """Resolve every column against the scope's columns only; anything else is refused."""
    schema: dict[str, object] = {
        CHAT_SCHEMA: {
            view: {c.name: c.type for c in VIEWS_BY_NAME[view].columns if c.name in cols}
            for view, cols in allowed_columns(scope).items()
        }
    }
    try:
        qualified = qualify(
            tree.copy(), schema=schema, db=CHAT_SCHEMA, dialect="postgres", identify=False
        )
    except OptimizeError as exc:
        found = re.search(r"Column '([^']+)'|Unknown column: (\w+)", str(exc))
        if found:
            column = found.group(1) or found.group(2)
            raise SqlRejectedError(
                "column_not_allowed",
                f"Column {column} doesn't exist or is not available to you"
                " (or is ambiguous: qualify it with its view).",
            ) from exc
        raise SqlRejectedError(
            "unresolved", "Some names in the query couldn't be resolved."
        ) from exc
    assert isinstance(qualified, exp.Query)
    return qualified


def _output_name(node: exp.Expression) -> str:
    """The output column's name; "" when sqlglot made one up (_col_0)."""
    name = (node.alias_or_name or "").lower()
    return "" if name.startswith("_col_") else name


def _is_count_like(node: exp.Expression) -> bool:
    if any(True for _ in node.find_all(exp.Count)):
        return True
    if any(c.name in COUNT_COLUMNS for c in node.find_all(exp.Column)):
        return not _is_rate_like(node)
    return bool(COUNT_NAME.match(_output_name(node)))


def _is_rate_like(node: exp.Expression) -> bool:
    if any(True for _ in node.find_all(*RATE_FUNCTIONS)):
        return True
    if any(c.name in RATE_COLUMNS for c in node.find_all(exp.Column)):
        return True
    return bool(RATE_NAME.match(_output_name(node)))


def _check_n_rule(tree: exp.Query) -> None:
    """Every rate or average comes out with its n (a count beside it)."""
    select = tree if isinstance(tree, exp.Select) else tree.find(exp.Select)
    if select is None:
        return
    outputs = select.expressions
    rates = [o for o in outputs if _is_rate_like(o)]
    if rates and not any(_is_count_like(o) and not _is_rate_like(o) for o in outputs):
        names = ", ".join(_output_name(r) or r.unalias().sql("postgres") for r in rates)
        raise SqlRejectedError(
            "missing_n",
            f"Add the n (the count behind it) as its own column for: {names}.",
        )


def _with_row_limit(tree: exp.Query) -> exp.Query:
    """Cap the rows at FETCH_LIMIT, keeping a smaller LIMIT the query already has."""
    limit = tree.args.get("limit")
    current = limit.expression if isinstance(limit, exp.Limit) else None
    if isinstance(current, exp.Literal) and current.is_int and int(current.name) <= FETCH_LIMIT:
        return tree
    return tree.limit(FETCH_LIMIT, copy=True)
