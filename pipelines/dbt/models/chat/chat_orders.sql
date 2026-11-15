{{ config(alias='orders') }}

-- Core window only, and no outcome columns (delivery dates, lateness, review score): an outcome
-- may only be counted for a mature order, so outcomes live in delivery_outcomes/review_outcomes.
select
    order_id,
    customer_unique_id,
    customer_state,
    customer_city,
    order_status,
    purchased_at,
    purchase_date,
    approved_at,
    item_count,
    seller_count,
    items_value_brl,
    freight_brl,
    payments_total_brl,
    gmv_brl,
    is_gmv_eligible
from {{ ref('fct_orders') }}
where window_period = 'core'
