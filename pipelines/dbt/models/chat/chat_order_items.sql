{{ config(alias='order_items') }}

-- Core window only.
select
    order_id,
    order_item_id,
    product_id,
    seller_id,
    category_en,
    seller_state,
    customer_state,
    order_status,
    purchase_date,
    price_brl,
    freight_brl,
    gmv_brl,
    is_gmv_eligible
from {{ ref('fct_order_items') }}
where window_period = 'core'
