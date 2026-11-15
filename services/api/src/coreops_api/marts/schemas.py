"""Response row models. Money is Decimal, which serialises to an exact string ("123.45");
rates, averages and day counts are numbers."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field

MATURE_ONLY = "Mature orders only (is_outcome_mature), as the mart computes it."
CORE_ONLY = "Core window only, as the mart computes it."


class WindowFlags(BaseModel):
    window_period: str
    is_core_window: bool


class OutcomeFlags(WindowFlags):
    is_outcome_mature: bool = Field(
        description="True when this order's delivery and review outcomes may be counted."
    )


class OrderRecord(OutcomeFlags):
    order_id: str
    customer_id: str
    customer_unique_id: str
    customer_state: str | None
    customer_city: str | None
    order_status: str
    purchased_at: datetime
    purchase_date: date
    approved_at: datetime | None
    delivered_to_carrier_at: datetime | None
    delivered_to_customer_at: datetime | None
    estimated_delivery_date: date | None
    item_count: int
    seller_count: int
    items_value_brl: Decimal
    freight_brl: Decimal
    payments_total_brl: Decimal | None
    gmv_brl: Decimal
    delivery_days: float | None
    days_vs_estimate: int | None
    is_late: bool | None
    has_date_anomaly: bool | None
    review_score: int | None
    is_gmv_eligible: bool


class OrderItemRecord(OutcomeFlags):
    order_id: str
    order_item_id: int
    product_id: str
    seller_id: str
    category_pt: str | None
    category_en: str
    seller_state: str | None
    customer_state: str | None
    order_status: str
    purchase_date: date
    price_brl: Decimal
    freight_brl: Decimal
    gmv_brl: Decimal
    is_gmv_eligible: bool


class OrderDetail(OrderRecord):
    items: list[OrderItemRecord]


class DeliveryRecord(OutcomeFlags):
    order_id: str
    first_seller_id: str | None
    seller_state: str | None
    customer_state: str | None
    route: str | None
    seller_count: int
    purchase_date: date
    delivered_to_carrier_at: datetime | None
    delivered_to_customer_at: datetime | None
    estimated_delivery_date: date | None
    delivery_days: float | None
    days_vs_estimate: int | None
    is_late: bool | None
    has_date_anomaly: bool | None


class ReviewRecord(OutcomeFlags):
    order_id: str
    review_id: str
    review_score: int
    review_comment_title: str | None
    review_comment_message: str | None
    review_created_at: datetime | None
    review_answered_at: datetime | None
    answer_lag_days: float | None
    reviews_on_order: int
    order_status: str
    purchase_date: date
    is_late: bool | None


class CustomerRecord(BaseModel):
    customer_unique_id: str
    customer_state: str | None
    customer_city: str | None
    first_order_date: date
    last_order_date: date
    orders_all_periods: int
    core_orders: int = Field(description=CORE_ONLY)
    gmv_brl: Decimal = Field(description=CORE_ONLY)
    last_core_order_date: date | None
    recency_days: int | None = Field(description="Days from the last core order to the as-of date.")


class SellerRecord(BaseModel):
    seller_id: str
    seller_zip_prefix: str | None
    seller_city: str | None
    seller_state: str | None
    first_sale_date: date | None
    last_sale_date: date | None
    core_orders: int = Field(description=CORE_ONLY)
    core_items: int = Field(description=CORE_ONLY)
    gmv_brl: Decimal = Field(description=CORE_ONLY)
    mature_delivered_orders: int = Field(description=MATURE_ONLY + " The n behind the rates.")
    late_rate: float | None = Field(description=MATURE_ONLY)
    avg_delivery_days: float | None = Field(description=MATURE_ONLY)
    mature_reviews: int = Field(
        description=MATURE_ONLY + " Mature orders with a review score: the n behind the score."
    )
    avg_review_score: float | None = Field(description=MATURE_ONLY)


class ProductRecord(BaseModel):
    product_id: str
    category_pt: str | None
    category_en: str
    category_source: str | None
    product_name_length: int | None
    product_description_length: int | None
    product_photos_qty: int | None
    product_weight_g: int | None
    product_length_cm: int | None
    product_height_cm: int | None
    product_width_cm: int | None


class DateRecord(WindowFlags):
    date_day: date
    week_start: date
    month_start: date
    iso_weekday: int
    is_after_as_of: bool


class SalesPoint(BaseModel):
    period_start: date = Field(
        description="The day, or the Monday/first of the month for weeks/months."
    )
    orders: int = Field(description="All orders placed (every status).")
    gmv_orders: int = Field(description="GMV-eligible orders with at least one item.")
    items: int
    gmv_brl: Decimal
    freight_brl: Decimal
    aov_brl: Decimal | None = Field(description="Σ gmv_brl / Σ gmv_orders over the period.")


class CategoryStateSales(BaseModel):
    category_en: str | None = None
    customer_state: str | None = None
    month_start: date | None = None
    items: int
    gmv_brl: Decimal
    freight_brl: Decimal


class DeliverySummary(BaseModel):
    group: str | None = Field(description="The group_by value; null for the overall summary.")
    orders: int = Field(description="Mature orders handed to the carrier in the range (n).")
    delivered_orders: int = Field(
        description="Of those, delivered to the customer: the n behind the rates."
    )
    late_orders: int
    late_rate: float | None = Field(description=MATURE_ONLY)
    avg_delivery_days: float | None = Field(description=MATURE_ONLY)
    p50_delivery_days: float | None = Field(description=MATURE_ONLY)
    p90_delivery_days: float | None = Field(description=MATURE_ONLY)
    avg_days_vs_estimate: float | None = Field(description=MATURE_ONLY)


class ReviewSummary(BaseModel):
    group: str | None = Field(description="The group_by value; null for the overall summary.")
    reviews: int = Field(description="Reviews of mature orders in the range (n).")
    avg_score: float | None = Field(description=MATURE_ONLY)
    share_score_1_2: float | None = Field(
        description="Share of 1- and 2-star reviews. " + MATURE_ONLY
    )
    share_score_5: float | None = Field(description=MATURE_ONLY)
    score_counts: dict[str, int] = Field(description="Reviews per score, '1' to '5'.")
    avg_answer_lag_days: float | None = Field(description=MATURE_ONLY)
