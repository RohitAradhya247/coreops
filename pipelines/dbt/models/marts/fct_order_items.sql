-- One row per item line. gmv_brl = price_brl when the order is GMV-eligible, else 0.
select
    order_id,
    order_item_id,
    product_id,
    seller_id,
    category_pt,
    category_en,
    seller_state,
    customer_state,
    order_status,
    purchase_date,
    price_brl,
    freight_brl,
    case when is_gmv_eligible then price_brl else 0 end as gmv_brl,
    window_period,
    is_core_window,
    is_outcome_mature,
    is_gmv_eligible
from {{ ref('int_order_items__enriched') }}
