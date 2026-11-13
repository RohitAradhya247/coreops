with items as (
    select * from {{ ref('stg_olist__order_items') }}
),

orders as (
    select * from {{ ref('int_orders__windowed') }}
),

customers as (
    select * from {{ ref('stg_olist__customers') }}
),

sellers as (
    select * from {{ ref('stg_olist__sellers') }}
),

products as (
    select * from {{ ref('int_products__categorised') }}
)

select
    i.order_id,
    i.order_item_id,
    i.product_id,
    i.seller_id,
    i.shipping_limit_at,
    i.price_brl,
    i.freight_brl,
    p.category_pt,
    p.category_en,
    s.seller_state,
    c.customer_state,
    o.order_status,
    o.purchase_date,
    o.window_period,
    o.is_core_window,
    o.is_outcome_mature,
    o.is_gmv_eligible
from items as i
inner join orders as o on o.order_id = i.order_id
inner join customers as c on c.customer_id = o.customer_id
inner join sellers as s on s.seller_id = i.seller_id
inner join products as p on p.product_id = i.product_id
