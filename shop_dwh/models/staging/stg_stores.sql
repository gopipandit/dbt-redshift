select
    store_id,
    store_name,
    store_type,
    city,
    state,
    country,
    opened_date,
    manager_name,
    created_at,
    updated_at
from {{ source('raw_shop', 'stores') }}
