select
    event_id,
    event_ts,
    cast(event_ts as date)  as event_date,
    user_id,
    (user_id is null)       as is_anonymous,
    session_id,
    event_type,
    product_id,
    page_url,
    device_type,
    user_agent,
    ip_address,
    country_code,
    referrer
from {{ source('raw_shop', 'web_events') }}
