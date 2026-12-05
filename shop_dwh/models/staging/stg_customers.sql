-- One row per customer: the latest version wins (raw is append-only).
with source as (
    select * from {{ source('raw_shop', 'customers') }}
),

ranked as (
    select
        *,
        row_number() over (partition by customer_id order by updated_at desc) as rn
    from source
)

select
    customer_id,
    trim(first_name)                                as first_name,
    trim(last_name)                                 as last_name,
    trim(first_name) || ' ' || trim(last_name)      as full_name,
    -- malformed emails become NULL instead of leaking into marts
    case when email like '%_@_%._%' then lower(trim(email)) end as email,
    phone,
    address_line,
    city,
    state,
    postal_code,
    country,
    birth_date,
    loyalty_tier,
    created_at,
    updated_at
from ranked
where rn = 1
