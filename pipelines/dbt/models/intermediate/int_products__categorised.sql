-- English category: Olist's translation, then the override seed, then 'unknown'.
with products as (
    select * from {{ ref('stg_olist__products') }}
),

translation as (
    select * from {{ ref('stg_olist__category_translation') }}
),

overrides as (
    select * from {{ ref('category_translation_overrides') }}
)

select
    p.product_id,
    coalesce(p.product_category_name, 'unknown') as category_pt,
    case
        when p.product_category_name is null then 'unknown'
        else coalesce(t.product_category_name_english, o.product_category_name_english, 'unknown')
    end as category_en,
    case
        when p.product_category_name is null then 'no_category'
        when t.product_category_name_english is not null then 'olist_translation'
        when o.product_category_name_english is not null then 'coreops_override'
        else 'untranslated'
    end as category_source,
    p.product_name_length,
    p.product_description_length,
    p.product_photos_qty,
    p.product_weight_g,
    p.product_length_cm,
    p.product_height_cm,
    p.product_width_cm
from products as p
left join translation as t on t.product_category_name = p.product_category_name
left join overrides as o on o.product_category_name = p.product_category_name
