-- N (outcome_maturity_days) must be at least ceil(p99) of purchase-to-delivery days for
-- delivered core orders, recomputed from the data on every build. With fewer than
-- maturity_check_min_orders such orders (the CI fixtures) a p99 means nothing, so the
-- test returns no rows; the row count is in the DQ report.
with delivered as (
    select delivery_days
    from {{ ref('fct_orders') }}
    where is_core_window and order_status = 'delivered' and delivery_days is not null
),

p as (
    select
        count(*) as delivered_core_orders,
        ceil(percentile_cont(0.99) within group (order by delivery_days)) as p99_days_ceil
    from delivered
)

select delivered_core_orders, p99_days_ceil, {{ var("outcome_maturity_days") | int }} as n
from p
where delivered_core_orders >= {{ var("maturity_check_min_orders") | int }}
  and {{ var("outcome_maturity_days") | int }} < p99_days_ceil
