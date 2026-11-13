-- Mature implies core, and core implies purchased on or before the as-of date.
select order_id, purchase_date, window_period, is_core_window, is_outcome_mature
from {{ ref('fct_orders') }}
where (is_outcome_mature and not is_core_window)
   or (is_core_window and purchase_date > {{ as_of_date() }})
   or (is_outcome_mature and purchase_date > {{ outcome_mature_through() }})
