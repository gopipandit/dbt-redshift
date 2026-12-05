select
    store_id,
    store_name,
    store_type,
    (store_type = 'online') as is_online,
    city,
    state,
    country,
    opened_date,
    manager_name
from {{ ref('stg_stores') }}
