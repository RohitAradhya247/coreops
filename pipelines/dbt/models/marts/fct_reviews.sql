-- One review per order (latest answered). Comments stay in Portuguese for Phase 5 triage.
select
    r.order_id,
    r.review_id,
    r.review_score,
    r.review_comment_title,
    r.review_comment_message,
    r.review_created_at,
    r.review_answered_at,
    r.answer_lag_days,
    r.reviews_on_order,
    o.order_status,
    o.purchase_date,
    o.is_late,
    o.window_period,
    o.is_core_window,
    o.is_outcome_mature
from {{ ref('int_reviews__one_per_order') }} as r
inner join {{ ref('fct_orders') }} as o on o.order_id = r.order_id
