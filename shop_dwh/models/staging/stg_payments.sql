-- One row per payment: batch 2 status changes arrive as newer versions of the same payment_id.
with source as (
    select * from {{ source('raw_shop', 'payments') }}
),

ranked as (
    select
        *,
        row_number() over (partition by payment_id order by updated_at desc) as rn
    from source
)

select
    payment_id,
    order_id,
    payment_method,
    payment_status,
    cast(amount as numeric(12, 2)) as amount,
    payment_ts,
    created_at,
    updated_at
from ranked
where rn = 1
