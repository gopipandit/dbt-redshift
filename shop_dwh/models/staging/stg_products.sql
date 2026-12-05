with source as (
    select * from {{ source('raw_shop', 'products') }}
),

ranked as (
    select
        *,
        row_number() over (partition by product_id order by updated_at desc) as rn
    from source
)

select
    product_id,
    sku,
    product_name,
    coalesce(category, 'Unknown')       as category,
    sub_category,
    brand,
    cast(unit_price as numeric(12, 2))  as unit_price,
    cast(cost_price as numeric(12, 2))  as cost_price,
    is_active,
    created_at,
    updated_at
from ranked
where rn = 1
