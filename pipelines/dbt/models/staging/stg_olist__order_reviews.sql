select
    review_id,
    order_id,
    review_score,
    nullif(trim(review_comment_title), '') as review_comment_title,
    nullif(trim(review_comment_message), '') as review_comment_message,
    review_creation_date as review_created_at,
    review_answer_timestamp as review_answered_at
from {{ source('olist', 'olist_order_reviews') }}
