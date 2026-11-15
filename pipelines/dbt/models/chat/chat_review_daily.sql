{{ config(alias='review_daily') }}

-- Mature reviews as counts and sums per purchase day x customer state x score (exec scope).
select
    r.purchase_date,
    o.customer_state,
    r.review_score,
    count(*) as reviews,
    count(r.answer_lag_days) as answer_lag_n,
    sum(r.answer_lag_days) as answer_lag_days_sum
from {{ ref('fct_reviews') }} as r
inner join {{ ref('fct_orders') }} as o on o.order_id = r.order_id
where r.is_outcome_mature
group by r.purchase_date, o.customer_state, r.review_score
