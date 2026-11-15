{{ config(alias='daily_sales_by_category_state') }}

-- Core window only.
select
    date_day,
    category_en,
    customer_state,
    items,
    gmv_brl,
    freight_brl
from {{ ref('fct_daily_sales_by_category_state') }}
where window_period = 'core'
