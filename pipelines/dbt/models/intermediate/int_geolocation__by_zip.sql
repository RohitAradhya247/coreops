{{ config(materialized='table') }}
-- One point per zip prefix: the median of its in-Brazil points (outside points dropped here).
select
    zip_prefix,
    percentile_cont(0.5) within group (order by lat) as lat,
    percentile_cont(0.5) within group (order by lng) as lng,
    count(*) as points_used
from {{ ref('stg_olist__geolocation') }}
where is_in_brazil_bbox
group by zip_prefix
