-- One row per person (customer_unique_id). Home = the customer record on their latest order.
-- GMV and order counts are core window only; recency is measured from the as-of date.
with orders as (
    select * from {{ ref('fct_orders') }}
),

latest as (
    select distinct on (customer_unique_id)
        customer_unique_id,
        customer_state,
        customer_city
    from orders
    order by customer_unique_id, purchased_at desc, order_id
),

agg as (
    select
        customer_unique_id,
        min(purchase_date) as first_order_date,
        max(purchase_date) as last_order_date,
        count(*) as orders_all_periods,
        count(*) filter (where is_core_window) as core_orders,
        coalesce(sum(gmv_brl) filter (where is_core_window), 0) as gmv_brl,
        max(purchase_date) filter (where is_core_window) as last_core_order_date
    from orders
    group by customer_unique_id
)

select
    a.customer_unique_id,
    l.customer_state,
    l.customer_city,
    a.first_order_date,
    a.last_order_date,
    a.orders_all_periods,
    a.core_orders,
    a.gmv_brl,
    a.last_core_order_date,
    {{ as_of_date() }} - a.last_core_order_date as recency_days
from agg as a
inner join latest as l on l.customer_unique_id = a.customer_unique_id
