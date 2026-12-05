-- One row per order: latest status wins. Bad rows are kept and flagged, not silently dropped.
with source as (
    select * from {{ source('raw_shop', 'orders') }}
),

ranked as (
    select
        *,
        row_number() over (partition by order_id order by updated_at desc) as rn
    from source
)

select
    order_id,
    customer_id,
    store_id,
    order_ts,
    status,
    coupon_code,
    shipping_city,
    shipping_state,
    shipping_postal_code,
    shipping_country,
    item_count,
    cast(items_amount  as numeric(12, 2)) as items_amount,
    cast(shipping_fee  as numeric(12, 2)) as shipping_fee,
    cast(total_amount  as numeric(12, 2)) as total_amount,
    (total_amount < 0)                    as has_negative_total,
    created_at,
    updated_at
from ranked
where rn = 1
