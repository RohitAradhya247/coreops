"""The Olist dataset: one spec per CSV file, used by the download check, the DDL and the loader.

This is the single place that says which files exist, which raw table each
one lands in, and the Postgres type of every column. Raw keeps the source
column names exactly (including Olist's `lenght` typos); staging renames them.
"""

from dataclasses import dataclass
from enum import StrEnum

KAGGLE_DATASET = "olistbr/brazilian-ecommerce"
ZIP_NAME = "brazilian-ecommerce.zip"


class ColType(StrEnum):
    """Column types used in raw. The value is the Postgres type."""

    TEXT = "text"
    INT = "integer"
    NUMERIC = "numeric(12,2)"
    FLOAT = "double precision"
    TIMESTAMP = "timestamp without time zone"


@dataclass(frozen=True)
class TableSpec:
    """One source CSV and the raw table it is loaded into."""

    file_name: str
    table: str
    columns: tuple[tuple[str, ColType], ...]

    @property
    def header(self) -> list[str]:
        return [name for name, _ in self.columns]


TXT, INT, NUM, FLT, TS = (
    ColType.TEXT,
    ColType.INT,
    ColType.NUMERIC,
    ColType.FLOAT,
    ColType.TIMESTAMP,
)

TABLES: tuple[TableSpec, ...] = (
    TableSpec(
        "olist_orders_dataset.csv",
        "olist_orders",
        (
            ("order_id", TXT),
            ("customer_id", TXT),
            ("order_status", TXT),
            ("order_purchase_timestamp", TS),
            ("order_approved_at", TS),
            ("order_delivered_carrier_date", TS),
            ("order_delivered_customer_date", TS),
            ("order_estimated_delivery_date", TS),
        ),
    ),
    TableSpec(
        "olist_order_items_dataset.csv",
        "olist_order_items",
        (
            ("order_id", TXT),
            ("order_item_id", INT),
            ("product_id", TXT),
            ("seller_id", TXT),
            ("shipping_limit_date", TS),
            ("price", NUM),
            ("freight_value", NUM),
        ),
    ),
    TableSpec(
        "olist_order_payments_dataset.csv",
        "olist_order_payments",
        (
            ("order_id", TXT),
            ("payment_sequential", INT),
            ("payment_type", TXT),
            ("payment_installments", INT),
            ("payment_value", NUM),
        ),
    ),
    TableSpec(
        "olist_order_reviews_dataset.csv",
        "olist_order_reviews",
        (
            ("review_id", TXT),
            ("order_id", TXT),
            ("review_score", INT),
            ("review_comment_title", TXT),
            ("review_comment_message", TXT),
            ("review_creation_date", TS),
            ("review_answer_timestamp", TS),
        ),
    ),
    TableSpec(
        "olist_customers_dataset.csv",
        "olist_customers",
        (
            ("customer_id", TXT),
            ("customer_unique_id", TXT),
            ("customer_zip_code_prefix", TXT),  # text: keeps leading zeros
            ("customer_city", TXT),
            ("customer_state", TXT),
        ),
    ),
    TableSpec(
        "olist_sellers_dataset.csv",
        "olist_sellers",
        (
            ("seller_id", TXT),
            ("seller_zip_code_prefix", TXT),
            ("seller_city", TXT),
            ("seller_state", TXT),
        ),
    ),
    TableSpec(
        "olist_products_dataset.csv",
        "olist_products",
        (
            ("product_id", TXT),
            ("product_category_name", TXT),
            ("product_name_lenght", INT),
            ("product_description_lenght", INT),
            ("product_photos_qty", INT),
            ("product_weight_g", INT),
            ("product_length_cm", INT),
            ("product_height_cm", INT),
            ("product_width_cm", INT),
        ),
    ),
    TableSpec(
        "olist_geolocation_dataset.csv",
        "olist_geolocation",
        (
            ("geolocation_zip_code_prefix", TXT),
            ("geolocation_lat", FLT),
            ("geolocation_lng", FLT),
            ("geolocation_city", TXT),
            ("geolocation_state", TXT),
        ),
    ),
    TableSpec(
        "product_category_name_translation.csv",
        "product_category_name_translation",
        (
            ("product_category_name", TXT),
            ("product_category_name_english", TXT),
        ),
    ),
)

EXPECTED_FILES: frozenset[str] = frozenset(spec.file_name for spec in TABLES)


def spec_for_table(table: str) -> TableSpec:
    """Look up a spec by raw table name."""
    for spec in TABLES:
        if spec.table == table:
            return spec
    raise KeyError(f"unknown raw table: {table}")
