-- GMV adds up the same way from items, orders, days and category/state, overall and for core.
with items as (
    select
        sum(price_brl) filter (where is_gmv_eligible) as all_gmv,
        sum(price_brl) filter (where is_gmv_eligible and is_core_window) as core_gmv
    from {{ ref('fct_order_items') }}
),

orders as (
    select sum(gmv_brl) as all_gmv, sum(gmv_brl) filter (where is_core_window) as core_gmv
    from {{ ref('fct_orders') }}
),

daily as (
    select sum(gmv_brl) as all_gmv, sum(gmv_brl) filter (where is_core_window) as core_gmv
    from {{ ref('fct_daily_sales') }}
),

cat_state as (
    select sum(gmv_brl) as all_gmv, sum(gmv_brl) filter (where is_core_window) as core_gmv
    from {{ ref('fct_daily_sales_by_category_state') }}
)

select *
from items, orders, daily, cat_state
where items.all_gmv is distinct from orders.all_gmv
   or items.all_gmv is distinct from daily.all_gmv
   or items.all_gmv is distinct from cat_state.all_gmv
   or items.core_gmv is distinct from orders.core_gmv
   or items.core_gmv is distinct from daily.core_gmv
   or items.core_gmv is distinct from cat_state.core_gmv
