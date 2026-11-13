-- Exactly one row, and it holds the configured as-of date and N.
select count(*) as row_count
from {{ ref('meta_as_of') }}
having count(*) <> 1
    or bool_or(as_of_date <> {{ as_of_date() }})
    or bool_or(outcome_maturity_days <> {{ var("outcome_maturity_days") | int }})
