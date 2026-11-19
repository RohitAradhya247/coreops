{{ config(alias='meta_as_of') }}

-- The rules in force, for the chatbot (docs/plans/phase-4.md, section 3).
select
    as_of_date,
    core_window_start,
    core_window_end,
    outcome_maturity_days,
    outcome_mature_through,
    orders_core,
    core_orders_mature,
    rule_summary
from {{ ref('meta_as_of') }}
