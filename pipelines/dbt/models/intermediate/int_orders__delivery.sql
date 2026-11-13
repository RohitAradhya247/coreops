-- Delivery timings per order. Real anomalies are flagged here, not failed as tests.
with orders as (
    select * from {{ ref('stg_olist__orders') }}
)

select
    order_id,
    purchased_at,
    approved_at,
    delivered_to_carrier_at,
    delivered_to_customer_at,
    estimated_delivery_date,
    round((extract(epoch from approved_at - purchased_at) / 86400)::numeric, 2) as days_to_approve,
    round((extract(epoch from delivered_to_carrier_at - purchased_at) / 86400)::numeric, 2)
        as days_to_carrier,
    round((extract(epoch from delivered_to_customer_at - purchased_at) / 86400)::numeric, 2)
        as delivery_days,
    -- Positive = delivered after the promised date, in whole calendar days.
    delivered_to_customer_at::date - estimated_delivery_date as days_vs_estimate,
    case
        when delivered_to_customer_at is null then null
        else delivered_to_customer_at::date > estimated_delivery_date
    end as is_late,
    coalesce(
        delivered_to_customer_at < delivered_to_carrier_at
        or delivered_to_carrier_at < purchased_at,
        false
    ) as has_date_anomaly
from orders
