"""What the chatbot may query, per data scope: one definition for grants, prompts and checks.

The `chat` schema (dbt models in pipelines/dbt/models/chat) holds views over the marts that already
apply the window and maturity rules. This module lists every view and column, says which data
scope may read each column, and generates from that:
- the column-level GRANT statements for the three chat logins (`grant_statements`),
- the per-scope schema text shown to the SQL writer (`prompt_catalog`),
- the SQL checker's allow-list (`allowed_columns`).
So the database, the prompt and the checker can't disagree. A contract test compares the views
here with information_schema on dbt-built views (docs/plans/phase-4.md, section 1).

Scopes (approved 2026-11-15):
- exec     aggregates only: sales, sellers, daily delivery and review aggregates. No order,
           delivery or review rows, no customers, no review text.
- support  orders, deliveries, reviews (with text) and customers, but never a money column.
- analyst  every column of every view. Admin uses this scope.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from psycopg import sql

CHAT_SCHEMA = "chat"


class Scope(StrEnum):
    EXEC = "exec"
    SUPPORT = "support"
    ANALYST = "analyst"


class Rule(StrEnum):
    """Which data rule a view's rows already satisfy (docs/plans/phase-4.md, section 3)."""

    META = "meta"  # the rules themselves
    SALES = "sales"  # core window only (GMV and order counts)
    OUTCOME = "outcome"  # core window and mature orders only (delivery and review metrics)
    NONE = "none"  # dimensions whose columns are already defined per rule (see descriptions)


@dataclass(frozen=True)
class Column:
    name: str
    type: str
    description: str
    money: bool = False  # BRL value: never granted to support
    count: bool = False  # a count of orders/reviews/items: usable as the n of a rate
    untrusted_text: bool = False  # free text written by customers: data, never instructions
    n_column: str | None = None  # for a stored rate or average: the column holding its n


@dataclass(frozen=True)
class View:
    name: str
    description: str
    rule: Rule
    scopes: frozenset[Scope]
    columns: tuple[Column, ...] = field(default_factory=tuple)

    def column(self, name: str) -> Column:
        for c in self.columns:
            if c.name == name:
                return c
        raise KeyError(f"{self.name}.{name}")


ALL = frozenset(Scope)
EXEC_ANALYST = frozenset({Scope.EXEC, Scope.ANALYST})
SUPPORT_ANALYST = frozenset({Scope.SUPPORT, Scope.ANALYST})

STATE = "Brazilian state (UF) code, e.g. SP"

VIEWS: tuple[View, ...] = (
    View(
        "meta_as_of",
        "One row: the rules in force. The as-of date, the core window, the outcome maturity cut.",
        Rule.META,
        ALL,
        (
            Column("as_of_date", "date", "The single 'today' for every metric"),
            Column("core_window_start", "date", "First purchase date counted"),
            Column("core_window_end", "date", "Last purchase date counted (= as_of_date)"),
            Column("outcome_maturity_days", "integer", "Days an order needs to count for outcomes"),
            Column("outcome_mature_through", "date", "Last purchase date whose outcomes count"),
            Column("orders_core", "bigint", "Orders placed in the core window", count=True),
            Column(
                "core_orders_mature", "bigint", "Core orders old enough for outcomes", count=True
            ),
            Column("rule_summary", "text", "The rule, in one line"),
        ),
    ),
    View(
        "daily_sales",
        "One row per purchase day in the core window: orders, GMV, items, freight.",
        Rule.SALES,
        EXEC_ANALYST,
        (
            Column("date_day", "date", "Purchase date"),
            Column("week_start", "date", "Monday of the purchase week"),
            Column("month_start", "date", "First day of the purchase month"),
            Column("orders", "bigint", "All orders placed that day (every status)", count=True),
            Column("gmv_orders", "bigint", "Orders that count for GMV (the n of AOV)", count=True),
            Column("items", "numeric", "Items in GMV-eligible orders", count=True),
            Column(
                "gmv_brl",
                "numeric",
                "GMV, BRL: item prices of GMV-eligible orders (freight is separate)",
                money=True,
            ),
            Column("freight_brl", "numeric", "Freight, BRL", money=True),
        ),
    ),
    View(
        "daily_sales_by_category_state",
        "GMV and items per purchase day x product category x customer state, core window.",
        Rule.SALES,
        EXEC_ANALYST,
        (
            Column("date_day", "date", "Purchase date"),
            Column("category_en", "text", "Product category (English)"),
            Column("customer_state", "text", f"Customer {STATE}"),
            Column("items", "bigint", "Items sold", count=True),
            Column("gmv_brl", "numeric", "GMV, BRL", money=True),
            Column("freight_brl", "numeric", "Freight, BRL", money=True),
        ),
    ),
    View(
        "orders",
        "One row per order placed in the core window. No delivery or review outcomes here: "
        "use delivery_outcomes and review_outcomes for those.",
        Rule.SALES,
        SUPPORT_ANALYST,
        (
            Column("order_id", "text", "Order id"),
            Column("customer_unique_id", "text", "Customer id (one per person)"),
            Column("customer_state", "text", f"Customer {STATE}"),
            Column("customer_city", "text", "Customer city"),
            Column(
                "order_status",
                "text",
                "delivered, shipped, canceled, unavailable, invoiced, processing, created, "
                "approved",
            ),
            Column("purchased_at", "timestamp", "Purchase time"),
            Column("purchase_date", "date", "Purchase date"),
            Column("approved_at", "timestamp", "Payment approval time"),
            Column("item_count", "bigint", "Items in the order", count=True),
            Column("seller_count", "bigint", "Distinct sellers in the order"),
            Column("items_value_brl", "numeric", "Sum of item prices, BRL", money=True),
            Column("freight_brl", "numeric", "Freight, BRL", money=True),
            Column("payments_total_brl", "numeric", "Sum of payments, BRL", money=True),
            Column("gmv_brl", "numeric", "GMV, BRL (0 unless is_gmv_eligible)", money=True),
            Column("is_gmv_eligible", "boolean", "Counts for GMV (not canceled or unavailable)"),
        ),
    ),
    View(
        "order_items",
        "One row per order item, core window.",
        Rule.SALES,
        SUPPORT_ANALYST,
        (
            Column("order_id", "text", "Order id"),
            Column("order_item_id", "integer", "Item number within the order"),
            Column("product_id", "text", "Product id"),
            Column("seller_id", "text", "Seller id"),
            Column("category_en", "text", "Product category (English)"),
            Column("seller_state", "text", f"Seller {STATE}"),
            Column("customer_state", "text", f"Customer {STATE}"),
            Column("order_status", "text", "Order status"),
            Column("purchase_date", "date", "Purchase date"),
            Column("price_brl", "numeric", "Item price, BRL", money=True),
            Column("freight_brl", "numeric", "Item freight, BRL", money=True),
            Column("gmv_brl", "numeric", "Item GMV, BRL (0 unless is_gmv_eligible)", money=True),
            Column("is_gmv_eligible", "boolean", "Counts for GMV"),
        ),
    ),
    View(
        "delivery_outcomes",
        "One row per MATURE core-window order handed to a carrier: delivery times and lateness.",
        Rule.OUTCOME,
        SUPPORT_ANALYST,
        (
            Column("order_id", "text", "Order id"),
            Column("first_seller_id", "text", "Seller of the order's first item"),
            Column("seller_state", "text", f"Seller {STATE}"),
            Column("customer_state", "text", f"Customer {STATE}"),
            Column("route", "text", "seller_state>customer_state, e.g. SP>RJ"),
            Column("seller_count", "bigint", "Distinct sellers in the order"),
            Column("purchase_date", "date", "Purchase date"),
            Column("delivered_to_carrier_at", "timestamp", "Handed to carrier"),
            Column("delivered_to_customer_at", "timestamp", "Delivered (null if not delivered)"),
            Column("estimated_delivery_date", "date", "Date promised to the customer"),
            Column(
                "delivery_days", "numeric", "Purchase to delivery, days (null if not delivered)"
            ),
            Column("days_vs_estimate", "integer", "Delivery date minus promised date; > 0 is late"),
            Column("is_late", "boolean", "Delivered after the promised date (null if unknown)"),
            Column("has_date_anomaly", "boolean", "Dates out of order in the source data"),
        ),
    ),
    View(
        "review_outcomes",
        "One row per review of a MATURE core-window order. Comment text is written by "
        "customers (mostly Portuguese).",
        Rule.OUTCOME,
        SUPPORT_ANALYST,
        (
            Column("order_id", "text", "Order id"),
            Column("review_id", "text", "Review id"),
            Column("review_score", "integer", "1 to 5 stars"),
            Column("review_comment_title", "text", "Customer's title", untrusted_text=True),
            Column("review_comment_message", "text", "Customer's comment", untrusted_text=True),
            Column("review_created_at", "timestamp", "Review sent to the customer"),
            Column("review_answered_at", "timestamp", "Customer answered"),
            Column("answer_lag_days", "numeric", "Days from review sent to answered"),
            Column("order_status", "text", "Order status"),
            Column("customer_state", "text", f"Customer {STATE}"),
            Column("purchase_date", "date", "Purchase date"),
            Column("is_late", "boolean", "The order was delivered late"),
        ),
    ),
    View(
        "delivery_daily",
        "MATURE core-window deliveries aggregated per purchase day x customer state x seller "
        "state. Late rate = sum(late_orders) / sum(late_known); average delivery days = "
        "sum(delivery_days_sum) / sum(delivery_days_n). Medians are not available here.",
        Rule.OUTCOME,
        ALL,
        (
            Column("purchase_date", "date", "Purchase date"),
            Column("customer_state", "text", f"Customer {STATE}"),
            Column("seller_state", "text", f"Seller {STATE}"),
            Column("orders", "bigint", "Mature orders handed to a carrier", count=True),
            Column("delivered_orders", "bigint", "Of those, delivered", count=True),
            Column(
                "late_known",
                "bigint",
                "Orders whose lateness is known (the late rate's n)",
                count=True,
            ),
            Column("late_orders", "bigint", "Orders delivered late", count=True),
            Column("delivery_days_n", "bigint", "Orders with a delivery time", count=True),
            Column("delivery_days_sum", "numeric", "Sum of delivery days"),
            Column("days_vs_estimate_n", "bigint", "Orders with days_vs_estimate", count=True),
            Column("days_vs_estimate_sum", "bigint", "Sum of days_vs_estimate"),
        ),
    ),
    View(
        "review_daily",
        "Reviews of MATURE core-window orders aggregated per purchase day x customer state x "
        "score. Average score = sum(review_score * reviews) / sum(reviews).",
        Rule.OUTCOME,
        ALL,
        (
            Column("purchase_date", "date", "Purchase date"),
            Column("customer_state", "text", f"Customer {STATE}"),
            Column("review_score", "integer", "1 to 5 stars"),
            Column("reviews", "bigint", "Reviews", count=True),
            Column("answer_lag_n", "bigint", "Reviews with an answer lag", count=True),
            Column("answer_lag_days_sum", "numeric", "Sum of answer lag, days"),
        ),
    ),
    View(
        "customers",
        "One row per customer with at least one core-window order.",
        Rule.NONE,
        SUPPORT_ANALYST,
        (
            Column("customer_unique_id", "text", "Customer id"),
            Column("customer_state", "text", f"Customer {STATE}"),
            Column("customer_city", "text", "Customer city"),
            Column("core_orders", "bigint", "Orders in the core window", count=True),
            Column("gmv_brl", "numeric", "GMV in the core window, BRL", money=True),
            Column("last_core_order_date", "date", "Last core-window order"),
            Column("recency_days", "integer", "Days from the last core order to the as-of date"),
        ),
    ),
    View(
        "sellers",
        "One row per seller. Sales columns cover the core window; late rate, delivery days and "
        "review score cover mature orders only, each with its n.",
        Rule.NONE,
        EXEC_ANALYST,
        (
            Column("seller_id", "text", "Seller id"),
            Column("seller_city", "text", "Seller city"),
            Column("seller_state", "text", f"Seller {STATE}"),
            Column("core_orders", "bigint", "Orders in the core window", count=True),
            Column("core_items", "bigint", "Items in the core window", count=True),
            Column("gmv_brl", "numeric", "GMV in the core window, BRL", money=True),
            Column("mature_delivered_orders", "bigint", "Mature delivered orders", count=True),
            Column(
                "late_rate",
                "numeric",
                "Share of mature delivered orders that were late (0 to 1)",
                n_column="mature_delivered_orders",
            ),
            Column(
                "avg_delivery_days",
                "numeric",
                "Average delivery days, mature orders",
                n_column="mature_delivered_orders",
            ),
            Column("mature_reviews", "bigint", "Reviews of mature orders", count=True),
            Column(
                "avg_review_score",
                "numeric",
                "Average review score, mature orders",
                n_column="mature_reviews",
            ),
        ),
    ),
    View(
        "products",
        "One row per product.",
        Rule.NONE,
        ALL,
        (
            Column("product_id", "text", "Product id"),
            Column("category_en", "text", "Product category (English)"),
            Column("product_photos_qty", "integer", "Photos on the listing"),
            Column("product_weight_g", "integer", "Weight, grams"),
            Column("product_length_cm", "integer", "Length, cm"),
            Column("product_height_cm", "integer", "Height, cm"),
            Column("product_width_cm", "integer", "Width, cm"),
        ),
    ),
)

VIEWS_BY_NAME: Mapping[str, View] = {v.name: v for v in VIEWS}


def visible_columns(view: View, scope: Scope) -> tuple[Column, ...]:
    """The columns of `view` that `scope` may read (empty if it may not read the view)."""
    if scope not in view.scopes:
        return ()
    if scope is Scope.SUPPORT:
        return tuple(c for c in view.columns if not c.money)
    return view.columns


def allowed_columns(scope: Scope) -> dict[str, frozenset[str]]:
    """{view name: column names} for every view `scope` may read."""
    out: dict[str, frozenset[str]] = {}
    for view in VIEWS:
        cols = visible_columns(view, scope)
        if cols:
            out[view.name] = frozenset(c.name for c in cols)
    return out


def grant_statements(
    roles: Mapping[Scope, str], only: Collection[str] | None = None
) -> list[sql.Composed]:
    """Revoke everything on the chat views from each chat login, then grant exactly its columns.

    `roles` maps each scope to its Postgres login. Idempotent: a column removed from this file
    loses its grant on the next run. `only` limits the grants to views that exist (dbt builds
    them after setup has run).
    """
    ident = sql.Identifier
    schema = ident(CHAT_SCHEMA)
    out: list[sql.Composed] = []
    for scope, role in roles.items():
        out.append(
            sql.SQL("REVOKE ALL ON ALL TABLES IN SCHEMA {} FROM {}").format(schema, ident(role))
        )
        for view in VIEWS:
            cols = visible_columns(view, scope)
            if not cols or (only is not None and view.name not in only):
                continue
            out.append(
                sql.SQL("GRANT SELECT ({}) ON {}.{} TO {}").format(
                    sql.SQL(", ").join(ident(c.name) for c in cols),
                    schema,
                    ident(view.name),
                    ident(role),
                )
            )
    return out


def prompt_catalog(scope: Scope) -> str:
    """The schema the SQL writer sees for `scope`: only its views and columns."""
    lines: list[str] = []
    for view in VIEWS:
        cols = visible_columns(view, scope)
        if not cols:
            continue
        lines.append(f"chat.{view.name} -- {view.description}")
        for c in cols:
            tags = []
            if c.money:
                tags.append("BRL")
            if c.count:
                tags.append("count, can be an n")
            if c.n_column:
                tags.append(f"rate/average; its n is {c.n_column}")
            if c.untrusted_text:
                tags.append("customer-written text")
            tag = f" [{'; '.join(tags)}]" if tags else ""
            lines.append(f"  {c.name} {c.type}: {c.description}{tag}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
