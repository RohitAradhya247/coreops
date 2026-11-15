{{ config(alias='sellers') }}

-- Sales columns are core-window; rates are mature-only with their n (as defined in dim_sellers).
select
    seller_id,
    seller_city,
    seller_state,
    core_orders,
    core_items,
    gmv_brl,
    mature_delivered_orders,
    late_rate,
    avg_delivery_days,
    mature_reviews,
    avg_review_score
from {{ ref('dim_sellers') }}
