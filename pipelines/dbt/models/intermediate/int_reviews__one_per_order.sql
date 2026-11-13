-- One review per order: the latest answered one. In the real data there are no ties on
-- (order_id, review_answered_at) (checked 2026-11-13); created_at and review_id make the
-- order fully deterministic anyway.
with reviews as (
    select
        *,
        row_number() over (
            partition by order_id
            order by review_answered_at desc, review_created_at desc, review_id
        ) as review_rank,
        count(*) over (partition by order_id) as reviews_on_order
    from {{ ref('stg_olist__order_reviews') }}
)

select
    order_id,
    review_id,
    review_score,
    review_comment_title,
    review_comment_message,
    review_created_at,
    review_answered_at,
    round((extract(epoch from review_answered_at - review_created_at) / 86400)::numeric, 2)
        as answer_lag_days,
    reviews_on_order
from reviews
where review_rank = 1
