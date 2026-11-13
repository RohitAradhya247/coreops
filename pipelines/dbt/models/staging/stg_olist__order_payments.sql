select
    order_id,
    payment_sequential,
    lower(trim(payment_type)) as payment_type,
    payment_installments,
    payment_value as payment_value_brl
from {{ source('olist', 'olist_order_payments') }}
