{{ config(alias='review_outcomes') }}

-- Mature orders only: the review metric rule. customer_state comes from the order, as in the
-- API's review summary.
select
    r.order_id,
    r.review_id,
    r.review_score,
    r.review_comment_title,
    r.review_comment_message,
    r.review_created_at,
    r.review_answered_at,
    r.answer_lag_days,
    r.order_status,
    o.customer_state,
    r.purchase_date,
    r.is_late
from {{ ref('fct_reviews') }} as r
inner join {{ ref('fct_orders') }} as o on o.order_id = r.order_id
where r.is_outcome_mature
