-- One row per order, every period kept. GMV and order counts filter on is_core_window;
-- delivery and review metrics filter on is_outcome_mature.
with orders as (
    select * from {{ ref('stg_olist__orders') }}
),

flags as (
    select * from {{ ref('int_orders__windowed') }}
),

totals as (
    select * from {{ ref('int_orders__totals') }}
),

delivery as (
    select * from {{ ref('int_orders__delivery') }}
),

reviews as (
    select * from {{ ref('int_reviews__one_per_order') }}
),

customers as (
    select * from {{ ref('stg_olist__customers') }}
)

select
    o.order_id,
    o.customer_id,
    c.customer_unique_id,
    c.customer_state,
    c.customer_city,
    o.order_status,
    o.purchased_at,
    o.purchase_date,
    o.approved_at,
    o.delivered_to_carrier_at,
    o.delivered_to_customer_at,
    o.estimated_delivery_date,
    t.item_count,
    t.seller_count,
    t.items_value_brl,
    t.freight_brl,
    t.payments_total_brl,
    case when f.is_gmv_eligible then t.items_value_brl else 0 end as gmv_brl,
    d.delivery_days,
    d.days_vs_estimate,
    d.is_late,
    d.has_date_anomaly,
    r.review_score,
    f.window_period,
    f.is_core_window,
    f.is_outcome_mature,
    f.is_gmv_eligible
from orders as o
inner join flags as f on f.order_id = o.order_id
inner join totals as t on t.order_id = o.order_id
inner join delivery as d on d.order_id = o.order_id
inner join customers as c on c.customer_id = o.customer_id
left join reviews as r on r.order_id = o.order_id
