-- Orders handed to the carrier. The route uses the order's first item's seller; seller_count
-- shows when an order shipped from more than one seller.
with first_seller as (
    select distinct on (order_id)
        order_id,
        seller_id,
        seller_state
    from {{ ref('int_order_items__enriched') }}
    order by order_id, order_item_id
)

select
    o.order_id,
    fs.seller_id as first_seller_id,
    fs.seller_state,
    o.customer_state,
    fs.seller_state || '>' || o.customer_state as route,
    o.seller_count,
    o.purchase_date,
    o.delivered_to_carrier_at,
    o.delivered_to_customer_at,
    o.estimated_delivery_date,
    o.delivery_days,
    o.days_vs_estimate,
    o.is_late,
    o.has_date_anomaly,
    o.window_period,
    o.is_core_window,
    o.is_outcome_mature
from {{ ref('fct_orders') }} as o
left join first_seller as fs on fs.order_id = o.order_id
where o.delivered_to_carrier_at is not null
