{{ config(alias='daily_sales') }}

-- Core window only: GMV and order counts use the core window. No per-day AOV (it would invite
-- averaging averages); AOV is sum(gmv_brl) / sum(gmv_orders).
select
    date_day,
    week_start,
    month_start,
    orders,
    gmv_orders,
    items,
    gmv_brl,
    freight_brl
from {{ ref('fct_daily_sales') }}
where window_period = 'core'
