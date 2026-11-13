-- One row: the rules in force, so the API, chatbot and Power BI read one set of values.
with orders as (
    select * from {{ ref('int_orders__windowed') }}
)

select
    {{ as_of_date() }} as as_of_date,
    date '{{ var("core_window_start") }}' as core_window_start,
    {{ as_of_date() }} as core_window_end,
    {{ var("outcome_maturity_days") | int }} as outcome_maturity_days,
    date '{{ var("core_window_start") }}' as maturity_reference_start,
    date '{{ var("maturity_reference_end") }}' as maturity_reference_end_exclusive,
    'p99 of purchase-to-delivery days, delivered core orders purchased in the reference period, '
    || 'rounded up' as maturity_basis,
    {{ outcome_mature_through() }} as outcome_mature_through,
    count(*) as orders_total,
    count(*) filter (where window_period = 'launch_2016') as orders_launch_2016,
    count(*) filter (where window_period = 'core') as orders_core,
    count(*) filter (where window_period = 'censored_tail_2018') as orders_censored_tail_2018,
    count(*) filter (where is_outcome_mature) as core_orders_mature,
    count(*) filter (where is_core_window and not is_outcome_mature) as core_orders_not_mature,
    date '{{ var("rule_approved_on") }}' as rule_approved_on,
    'flag, not trim: window_period on every order; GMV and order counts use core; '
    || 'delivery and review metrics use is_outcome_mature' as rule_summary
from orders
