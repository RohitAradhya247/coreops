-- The chat views hold exactly the rows the rules allow (docs/plans/phase-4.md, section 3).
-- Returns one row per broken rule; none means the views apply the rules.
with meta as (select * from {{ ref('meta_as_of') }}),
checks as (
    select 'orders = core orders' as rule,
        (select count(*) from {{ ref('chat_orders') }}) as got,
        (select count(*) from {{ ref('fct_orders') }} where window_period = 'core') as expected
    union all
    select 'orders inside the core window',
        (select count(*) from {{ ref('chat_orders') }} o, meta m
         where o.purchase_date not between m.core_window_start and m.core_window_end),
        0
    union all
    select 'order_items = core items',
        (select count(*) from {{ ref('chat_order_items') }}),
        (select count(*) from {{ ref('fct_order_items') }} where window_period = 'core')
    union all
    select 'daily_sales = core days',
        (select count(*) from {{ ref('chat_daily_sales') }}),
        (select count(*) from {{ ref('fct_daily_sales') }} where window_period = 'core')
    union all
    select 'daily_sales gmv = core gmv',
        (select coalesce(sum(gmv_brl), 0) from {{ ref('chat_daily_sales') }}),
        (select coalesce(sum(gmv_brl), 0) from {{ ref('fct_orders') }} where window_period = 'core')
    union all
    select 'delivery_outcomes = mature deliveries',
        (select count(*) from {{ ref('chat_delivery_outcomes') }}),
        (select count(*) from {{ ref('fct_deliveries') }} where is_outcome_mature)
    union all
    select 'deliveries purchased by the maturity cut',
        (select count(*) from {{ ref('chat_delivery_outcomes') }} d, meta m
         where d.purchase_date not between m.core_window_start and m.outcome_mature_through),
        0
    union all
    select 'delivery_daily orders = mature deliveries',
        (select coalesce(sum(orders), 0) from {{ ref('chat_delivery_daily') }}),
        (select count(*) from {{ ref('fct_deliveries') }} where is_outcome_mature)
    union all
    select 'delivery_daily late = mature late',
        (select coalesce(sum(late_orders), 0) from {{ ref('chat_delivery_daily') }}),
        (select count(*) from {{ ref('fct_deliveries') }} where is_outcome_mature and is_late)
    union all
    select 'review_outcomes = mature reviews',
        (select count(*) from {{ ref('chat_review_outcomes') }}),
        (select count(*) from {{ ref('fct_reviews') }} where is_outcome_mature)
    union all
    select 'review_daily reviews = mature reviews',
        (select coalesce(sum(reviews), 0) from {{ ref('chat_review_daily') }}),
        (select count(*) from {{ ref('fct_reviews') }} where is_outcome_mature)
)
select rule, got, expected from checks where got <> expected
