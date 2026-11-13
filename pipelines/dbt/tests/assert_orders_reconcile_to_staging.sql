-- fct_orders keeps every order: same count as staging (and raw), none lost to a join.
select 'fct_orders' as model, f.n as model_rows, s.n as staging_rows
from (select count(*) as n from {{ ref('fct_orders') }}) as f
cross join (select count(*) as n from {{ ref('stg_olist__orders') }}) as s
where f.n <> s.n
