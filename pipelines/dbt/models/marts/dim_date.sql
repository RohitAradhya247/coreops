-- Calendar spine from the first to the last purchase date, with the window flag per day.
with bounds as (
    select min(purchase_date) as first_day, max(purchase_date) as last_day
    from {{ ref('stg_olist__orders') }}
),

days as (
    select generate_series(first_day, last_day, interval '1 day')::date as date_day
    from bounds
)

select
    date_day,
    date_trunc('week', date_day)::date as week_start,
    date_trunc('month', date_day)::date as month_start,
    extract(isodow from date_day)::int as iso_weekday,
    {{ window_period('date_day') }} as window_period,
    {{ window_period('date_day') }} = 'core' as is_core_window,
    date_day > {{ as_of_date() }} as is_after_as_of
from days
