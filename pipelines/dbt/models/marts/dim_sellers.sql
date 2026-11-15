-- One row per seller. GMV and counts: core window. Delivery and review metrics: mature
-- orders only (is_outcome_mature), as approved.
with sellers as (
    select * from {{ ref('stg_olist__sellers') }}
),

items as (
    select * from {{ ref('fct_order_items') }}
),

seller_orders as (
    select distinct seller_id, order_id from items
),

sales as (
    select
        seller_id,
        min(purchase_date) as first_sale_date,
        max(purchase_date) as last_sale_date,
        count(distinct order_id) filter (where is_core_window and is_gmv_eligible) as core_orders,
        count(*) filter (where is_core_window and is_gmv_eligible) as core_items,
        coalesce(sum(gmv_brl) filter (where is_core_window), 0) as gmv_brl
    from items
    group by seller_id
),

outcomes as (
    select
        so.seller_id,
        count(*) filter (where o.delivered_to_customer_at is not null) as mature_delivered_orders,
        avg(o.is_late::int) filter (where o.is_late is not null) as late_rate,
        avg(o.delivery_days) as avg_delivery_days,
        -- The n behind avg_review_score: mature orders that have a review score.
        count(o.review_score) as mature_reviews,
        avg(o.review_score) as avg_review_score
    from seller_orders as so
    inner join {{ ref('fct_orders') }} as o on o.order_id = so.order_id
    where o.is_outcome_mature
    group by so.seller_id
)

select
    s.seller_id,
    s.seller_zip_prefix,
    s.seller_city,
    s.seller_state,
    sa.first_sale_date,
    sa.last_sale_date,
    coalesce(sa.core_orders, 0) as core_orders,
    coalesce(sa.core_items, 0) as core_items,
    coalesce(sa.gmv_brl, 0) as gmv_brl,
    coalesce(oc.mature_delivered_orders, 0) as mature_delivered_orders,
    round(oc.late_rate, 4) as late_rate,
    round(oc.avg_delivery_days, 2) as avg_delivery_days,
    coalesce(oc.mature_reviews, 0) as mature_reviews,
    round(oc.avg_review_score, 2) as avg_review_score
from sellers as s
left join sales as sa on sa.seller_id = s.seller_id
left join outcomes as oc on oc.seller_id = s.seller_id
