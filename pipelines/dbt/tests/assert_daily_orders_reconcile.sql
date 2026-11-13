-- Daily order counts add up to fct_orders, in total and for the core window.
select d.all_orders, d.core_orders, o.all_orders, o.core_orders
from (
    select sum(orders) as all_orders, sum(orders) filter (where is_core_window) as core_orders
    from {{ ref('fct_daily_sales') }}
) as d
cross join (
    select count(*) as all_orders, count(*) filter (where is_core_window) as core_orders
    from {{ ref('fct_orders') }}
) as o
where d.all_orders <> o.all_orders or d.core_orders <> o.core_orders
