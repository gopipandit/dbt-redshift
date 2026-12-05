select
    order_item_id,
    order_id,
    product_id,
    quantity,
    cast(unit_price   as numeric(12, 2)) as unit_price,
    cast(discount_pct as numeric(5, 2))  as discount_pct,
    cast(line_total   as numeric(12, 2)) as line_total,
    created_at,
    updated_at
from {{ source('raw_shop', 'order_items') }}
