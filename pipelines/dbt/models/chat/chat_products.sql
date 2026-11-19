{{ config(alias='products') }}

select
    product_id,
    category_en,
    product_photos_qty,
    product_weight_g,
    product_length_cm,
    product_height_cm,
    product_width_cm
from {{ ref('dim_products') }}
