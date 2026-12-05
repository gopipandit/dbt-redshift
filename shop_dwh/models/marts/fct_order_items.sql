-- Grain: one row per order line, denormalised with order and product attributes.
-- Note: cost uses the product's CURRENT cost_price. A snapshot would give the historical value.
select
    i.order_item_id,
    i.order_id,
    o.customer_id,
    o.store_id,
    o.order_date,
    o.status                                           as order_status,
    i.product_id,
    p.category,
    p.sub_category,
    p.brand,
    i.quantity,
    i.unit_price,
    i.discount_pct,
    i.line_total,
    cast(i.quantity * p.cost_price as numeric(12, 2))  as line_cost,
    cast(i.line_total - i.quantity * p.cost_price as numeric(12, 2)) as gross_margin
from {{ ref('stg_order_items') }} as i
inner join {{ ref('fct_orders') }} as o
    on i.order_id = o.order_id
left join {{ ref('stg_products') }} as p
    on i.product_id = p.product_id
