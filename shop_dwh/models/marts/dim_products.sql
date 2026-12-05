-- Grain: SCD Type 2 — one row per product version (valid_from to valid_to).
with sales as (
    select
        product_id,
        sum(quantity)     as units_sold,
        sum(line_total)   as item_revenue,
        sum(gross_margin) as gross_margin
    from {{ ref('fct_order_items') }}
    where order_status not in ('cancelled', 'returned')
    group by product_id
)

select
    p.dbt_scd_id                     as product_sk,
    p.product_id,
    p.sku,
    p.product_name,
    p.category,
    p.sub_category,
    p.brand,
    p.unit_price,
    p.cost_price,
    p.unit_price - p.cost_price      as unit_margin,
    p.is_active,
    coalesce(s.units_sold, 0)        as units_sold,
    coalesce(s.item_revenue, 0)      as item_revenue,
    coalesce(s.gross_margin, 0)      as gross_margin,
    p.dbt_valid_from                 as valid_from,
    p.dbt_valid_to                   as valid_to,
    (p.dbt_valid_to is null)         as is_current
from {{ ref('snap_products') }} as p
left join sales as s
    on p.product_id = s.product_id
