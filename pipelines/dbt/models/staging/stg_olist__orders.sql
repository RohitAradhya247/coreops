select
    order_id,
    customer_id,
    lower(trim(order_status)) as order_status,
    order_purchase_timestamp as purchased_at,
    order_purchase_timestamp::date as purchase_date,
    order_approved_at as approved_at,
    order_delivered_carrier_date as delivered_to_carrier_at,
    order_delivered_customer_date as delivered_to_customer_at,
    order_estimated_delivery_date::date as estimated_delivery_date
from {{ source('olist', 'olist_orders') }}
