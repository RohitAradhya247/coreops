{{ config(alias='delivery_outcomes') }}

-- Mature orders only (is_outcome_mature implies the core window): the delivery metric rule.
select
    order_id,
    first_seller_id,
    seller_state,
    customer_state,
    route,
    seller_count,
    purchase_date,
    delivered_to_carrier_at,
    delivered_to_customer_at,
    estimated_delivery_date,
    delivery_days,
    days_vs_estimate,
    is_late,
    has_date_anomaly
from {{ ref('fct_deliveries') }}
where is_outcome_mature
