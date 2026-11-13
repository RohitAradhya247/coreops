-- Items, GMV and freight per day, category and customer state, GMV-eligible orders only.
-- No order count on purpose: an order with two categories would be counted twice.
select
    purchase_date as date_day,
    category_en,
    customer_state,
    count(*) as items,
    sum(gmv_brl) as gmv_brl,
    sum(freight_brl) as freight_brl,
    window_period,
    is_core_window
from {{ ref('fct_order_items') }}
where is_gmv_eligible
group by purchase_date, category_en, customer_state, window_period, is_core_window
