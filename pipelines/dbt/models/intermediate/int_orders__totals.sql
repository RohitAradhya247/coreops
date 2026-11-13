-- Money per order. items_value_brl is the sum of item prices whatever the status;
-- GMV (which excludes canceled and unavailable orders) is applied in the marts.
with orders as (
    select order_id from {{ ref('stg_olist__orders') }}
),

items as (
    select
        order_id,
        count(*) as item_count,
        count(distinct seller_id) as seller_count,
        sum(price_brl) as items_value_brl,
        sum(freight_brl) as freight_brl
    from {{ ref('stg_olist__order_items') }}
    group by order_id
),

payments as (
    select
        order_id,
        count(*) as payment_count,
        sum(payment_value_brl) as payments_total_brl,
        max(payment_installments) as max_installments
    from {{ ref('stg_olist__order_payments') }}
    group by order_id
)

select
    o.order_id,
    coalesce(i.item_count, 0) as item_count,
    coalesce(i.seller_count, 0) as seller_count,
    coalesce(i.items_value_brl, 0) as items_value_brl,
    coalesce(i.freight_brl, 0) as freight_brl,
    coalesce(p.payment_count, 0) as payment_count,
    coalesce(p.payments_total_brl, 0) as payments_total_brl,
    p.max_installments
from orders as o
left join items as i on i.order_id = o.order_id
left join payments as p on p.order_id = o.order_id
