-- Grain: one row per order. Orders with a negative total (bad source data) are excluded.
select
    o.order_id,
    o.customer_id,
    o.store_id,
    cast(o.order_ts as date)                         as order_date,
    o.order_ts,
    o.status,
    (o.coupon_code is not null)                      as has_coupon,
    o.shipping_city,
    o.shipping_state,
    o.shipping_country,
    o.item_count,
    o.items_amount,
    o.shipping_fee,
    o.total_amount,
    -- revenue we actually keep: cancelled and returned orders count as zero
    case when o.status in ('cancelled', 'returned') then 0 else o.total_amount end as net_revenue,
    p.payment_attempts,
    p.failed_attempts,
    p.amount_paid,
    p.amount_refunded,
    p.payment_method,
    p.final_payment_status,
    o.created_at,
    o.updated_at
from {{ ref('stg_orders') }} as o
left join {{ ref('int_order_payments') }} as p
    on o.order_id = p.order_id
where not o.has_negative_total
