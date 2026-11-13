-- Company-level sales per day, zero-filled. GMV figures cover GMV-eligible orders only.
-- "Current" and trend figures must filter on is_core_window.
with days as (
    select * from {{ ref('dim_date') }}
),

orders as (
    select
        purchase_date,
        count(*) as orders,
        count(*) filter (where is_gmv_eligible and item_count > 0) as gmv_orders,
        sum(item_count) filter (where is_gmv_eligible) as items,
        sum(gmv_brl) as gmv_brl,
        sum(freight_brl) filter (where is_gmv_eligible) as freight_brl
    from {{ ref('fct_orders') }}
    group by purchase_date
)

select
    d.date_day,
    d.week_start,
    d.month_start,
    coalesce(o.orders, 0) as orders,
    coalesce(o.gmv_orders, 0) as gmv_orders,
    coalesce(o.items, 0) as items,
    coalesce(o.gmv_brl, 0) as gmv_brl,
    coalesce(o.freight_brl, 0) as freight_brl,
    round(o.gmv_brl / nullif(o.gmv_orders, 0), 2) as aov_brl,
    d.window_period,
    d.is_core_window
from days as d
left join orders as o on o.purchase_date = d.date_day
