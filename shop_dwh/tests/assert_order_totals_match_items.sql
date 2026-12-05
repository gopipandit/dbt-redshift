-- Singular test: returns the orders whose header amount differs from the sum of their lines.
-- The test passes when this query returns zero rows.
select
    o.order_id,
    o.items_amount,
    sum(i.line_total) as items_total
from {{ ref('fct_orders') }} as o
inner join {{ ref('stg_order_items') }} as i
    on o.order_id = i.order_id
group by o.order_id, o.items_amount
having abs(o.items_amount - sum(i.line_total)) > 0.05
