select
    order_id,
    order_item_id,
    product_id,
    seller_id,
    shipping_limit_date as shipping_limit_at,
    price as price_brl,
    freight_value as freight_brl
from {{ source('olist', 'olist_order_items') }}
