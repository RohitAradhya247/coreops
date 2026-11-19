{{ config(alias='customers') }}

-- Customers with at least one core-window order; only core-window columns (no all-period counts).
select
    customer_unique_id,
    customer_state,
    customer_city,
    core_orders,
    gmv_brl,
    last_core_order_date,
    recency_days
from {{ ref('dim_customers') }}
where core_orders > 0
