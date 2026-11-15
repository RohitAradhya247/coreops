"""The marts, declared column by column (no reflection), matching what dbt builds.

The contract test (services/api/tests/contract) compares these declarations with
information_schema on dbt-built marts, so a change in a dbt model that isn't mirrored here fails CI.
"""

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    Integer,
    MetaData,
    Numeric,
    Table,
    Text,
)

metadata = MetaData(schema="marts")


def _window_flags() -> list[Column[object]]:
    return [Column("window_period", Text), Column("is_core_window", Boolean)]


def _outcome_flag() -> Column[object]:
    return Column("is_outcome_mature", Boolean)


fct_orders = Table(
    "fct_orders",
    metadata,
    Column("order_id", Text, primary_key=True),
    Column("customer_id", Text),
    Column("customer_unique_id", Text),
    Column("customer_state", Text),
    Column("customer_city", Text),
    Column("order_status", Text),
    Column("purchased_at", DateTime),
    Column("purchase_date", Date),
    Column("approved_at", DateTime),
    Column("delivered_to_carrier_at", DateTime),
    Column("delivered_to_customer_at", DateTime),
    Column("estimated_delivery_date", Date),
    Column("item_count", BigInteger),
    Column("seller_count", BigInteger),
    Column("items_value_brl", Numeric),
    Column("freight_brl", Numeric),
    Column("payments_total_brl", Numeric),
    Column("gmv_brl", Numeric),
    Column("delivery_days", Numeric),
    Column("days_vs_estimate", Integer),
    Column("is_late", Boolean),
    Column("has_date_anomaly", Boolean),
    Column("review_score", Integer),
    *_window_flags(),
    _outcome_flag(),
    Column("is_gmv_eligible", Boolean),
)

fct_order_items = Table(
    "fct_order_items",
    metadata,
    Column("order_id", Text, primary_key=True),
    Column("order_item_id", Integer, primary_key=True),
    Column("product_id", Text),
    Column("seller_id", Text),
    Column("category_pt", Text),
    Column("category_en", Text),
    Column("seller_state", Text),
    Column("customer_state", Text),
    Column("order_status", Text),
    Column("purchase_date", Date),
    Column("price_brl", Numeric(12, 2)),
    Column("freight_brl", Numeric(12, 2)),
    Column("gmv_brl", Numeric),
    *_window_flags(),
    _outcome_flag(),
    Column("is_gmv_eligible", Boolean),
)

fct_deliveries = Table(
    "fct_deliveries",
    metadata,
    Column("order_id", Text, primary_key=True),
    Column("first_seller_id", Text),
    Column("seller_state", Text),
    Column("customer_state", Text),
    Column("route", Text),
    Column("seller_count", BigInteger),
    Column("purchase_date", Date),
    Column("delivered_to_carrier_at", DateTime),
    Column("delivered_to_customer_at", DateTime),
    Column("estimated_delivery_date", Date),
    Column("delivery_days", Numeric),
    Column("days_vs_estimate", Integer),
    Column("is_late", Boolean),
    Column("has_date_anomaly", Boolean),
    *_window_flags(),
    _outcome_flag(),
)

fct_reviews = Table(
    "fct_reviews",
    metadata,
    Column("order_id", Text, primary_key=True),
    Column("review_id", Text),
    Column("review_score", Integer),
    Column("review_comment_title", Text),
    Column("review_comment_message", Text),
    Column("review_created_at", DateTime),
    Column("review_answered_at", DateTime),
    Column("answer_lag_days", Numeric),
    Column("reviews_on_order", BigInteger),
    Column("order_status", Text),
    Column("purchase_date", Date),
    Column("is_late", Boolean),
    *_window_flags(),
    _outcome_flag(),
)

dim_customers = Table(
    "dim_customers",
    metadata,
    Column("customer_unique_id", Text, primary_key=True),
    Column("customer_state", Text),
    Column("customer_city", Text),
    Column("first_order_date", Date),
    Column("last_order_date", Date),
    Column("orders_all_periods", BigInteger),
    Column("core_orders", BigInteger),
    Column("gmv_brl", Numeric),
    Column("last_core_order_date", Date),
    Column("recency_days", Integer),
)

dim_sellers = Table(
    "dim_sellers",
    metadata,
    Column("seller_id", Text, primary_key=True),
    Column("seller_zip_prefix", Text),
    Column("seller_city", Text),
    Column("seller_state", Text),
    Column("first_sale_date", Date),
    Column("last_sale_date", Date),
    Column("core_orders", BigInteger),
    Column("core_items", BigInteger),
    Column("gmv_brl", Numeric),
    Column("mature_delivered_orders", BigInteger),
    Column("late_rate", Numeric),
    Column("avg_delivery_days", Numeric),
    Column("mature_reviews", BigInteger),
    Column("avg_review_score", Numeric),
)

dim_products = Table(
    "dim_products",
    metadata,
    Column("product_id", Text, primary_key=True),
    Column("category_pt", Text),
    Column("category_en", Text),
    Column("category_source", Text),
    Column("product_name_length", Integer),
    Column("product_description_length", Integer),
    Column("product_photos_qty", Integer),
    Column("product_weight_g", Integer),
    Column("product_length_cm", Integer),
    Column("product_height_cm", Integer),
    Column("product_width_cm", Integer),
)

dim_date = Table(
    "dim_date",
    metadata,
    Column("date_day", Date, primary_key=True),
    Column("week_start", Date),
    Column("month_start", Date),
    Column("iso_weekday", Integer),
    *_window_flags(),
    Column("is_after_as_of", Boolean),
)

fct_daily_sales = Table(
    "fct_daily_sales",
    metadata,
    Column("date_day", Date, primary_key=True),
    Column("week_start", Date),
    Column("month_start", Date),
    Column("orders", BigInteger),
    Column("gmv_orders", BigInteger),
    Column("items", Numeric),
    Column("gmv_brl", Numeric),
    Column("freight_brl", Numeric),
    Column("aov_brl", Numeric),
    *_window_flags(),
)

fct_daily_sales_by_category_state = Table(
    "fct_daily_sales_by_category_state",
    metadata,
    Column("date_day", Date, primary_key=True),
    Column("category_en", Text, primary_key=True),
    Column("customer_state", Text, primary_key=True),
    Column("items", BigInteger),
    Column("gmv_brl", Numeric),
    Column("freight_brl", Numeric),
    *_window_flags(),
)

meta_as_of = Table(
    "meta_as_of",
    metadata,
    Column("as_of_date", Date),
    Column("core_window_start", Date),
    Column("core_window_end", Date),
    Column("outcome_maturity_days", Integer),
    Column("maturity_reference_start", Date),
    Column("maturity_reference_end_exclusive", Date),
    Column("maturity_basis", Text),
    Column("outcome_mature_through", Date),
    Column("orders_total", BigInteger),
    Column("orders_launch_2016", BigInteger),
    Column("orders_core", BigInteger),
    Column("orders_censored_tail_2018", BigInteger),
    Column("core_orders_mature", BigInteger),
    Column("core_orders_not_mature", BigInteger),
    Column("rule_approved_on", Date),
    Column("rule_summary", Text),
)
