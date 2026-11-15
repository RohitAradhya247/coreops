{{ config(alias='delivery_daily') }}

-- Mature deliveries as counts and sums per purchase day x customer state x seller state, so the
-- exec scope can compute late rate and average days without row-level access. Each sum has its
-- own n, so every average reproduces /v1/deliveries/summary exactly (make chat-parity).
select
    purchase_date,
    customer_state,
    seller_state,
    count(*) as orders,
    count(delivered_to_customer_at) as delivered_orders,
    count(is_late) as late_known,
    count(*) filter (where is_late) as late_orders,
    count(delivery_days) as delivery_days_n,
    sum(delivery_days) as delivery_days_sum,
    count(days_vs_estimate) as days_vs_estimate_n,
    sum(days_vs_estimate) as days_vs_estimate_sum
from {{ ref('fct_deliveries') }}
where is_outcome_mature
group by purchase_date, customer_state, seller_state
