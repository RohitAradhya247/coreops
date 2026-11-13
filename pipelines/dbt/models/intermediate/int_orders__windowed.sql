-- The approved business flags, computed once per order and read everywhere else.
--   window_period       launch_2016 / core / censored_tail_2018, from the purchase date
--   is_core_window      GMV and order counts use these orders only
--   is_outcome_mature   delivery and review metrics use these orders only:
--                       core and purchased on or before as-of date - outcome_maturity_days
--   is_gmv_eligible     every status except canceled and unavailable
with orders as (
    select * from {{ ref('stg_olist__orders') }}
),

flagged as (
    select
        order_id,
        customer_id,
        order_status,
        purchased_at,
        purchase_date,
        {{ window_period('purchase_date') }} as window_period,
        order_status not in ('canceled', 'unavailable') as is_gmv_eligible
    from orders
)

select
    *,
    window_period = 'core' as is_core_window,
    (window_period = 'core' and purchase_date <= {{ outcome_mature_through() }}) as is_outcome_mature
from flagged
