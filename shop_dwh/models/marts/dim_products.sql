-- Grain: one row per product, with sales totals (cancelled and returned orders excluded).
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
    coalesce(s.gross_margin, 0)      as gross_margin
from {{ ref('stg_products') }} as p
left join sales as s
    on p.product_id = s.product_id
