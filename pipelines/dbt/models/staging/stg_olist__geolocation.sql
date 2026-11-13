-- Many rows per zip prefix. Points outside Brazil's bounding box are flagged, not dropped.
select
    lpad(trim(geolocation_zip_code_prefix), 5, '0') as zip_prefix,
    geolocation_lat as lat,
    geolocation_lng as lng,
    lower(trim(geolocation_city)) as city,
    upper(trim(geolocation_state)) as state,
    (geolocation_lat between -34 and 6 and geolocation_lng between -74 and -34) as is_in_brazil_bbox
from {{ source('olist', 'olist_geolocation') }}
