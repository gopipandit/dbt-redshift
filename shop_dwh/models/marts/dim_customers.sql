-- Grain: SCD Type 2 — one row per customer version (valid_from to valid_to).
with customers as (
    select * from {{ ref('snap_customers') }}
),

order_stats as (
    select
        customer_id,
        count(*)         as lifetime_orders,
        sum(net_revenue) as lifetime_net_revenue,
        min(order_ts)    as first_order_ts,
        max(order_ts)    as last_order_ts
    from {{ ref('fct_orders') }}
    group by customer_id
),

latest as (
    select max(order_ts) as ts from {{ ref('fct_orders') }}
)

select
    c.dbt_scd_id                               as customer_sk,
    c.customer_id,
    c.full_name,
    c.email,
    c.city,
    c.state,
    c.country,
    c.loyalty_tier,
    c.created_at                               as signup_ts,
    coalesce(s.lifetime_orders, 0)             as lifetime_orders,
    coalesce(s.lifetime_net_revenue, 0)        as lifetime_net_revenue,
    s.first_order_ts,
    s.last_order_ts,
    case
        when s.lifetime_orders is null then 'never_ordered'
        when s.last_order_ts >= {{ dbt.dateadd('day', -90, 'latest.ts') }} then 'active'
        else 'lapsed'
    end                                        as customer_status,
    c.dbt_valid_from                           as valid_from,
    c.dbt_valid_to                             as valid_to,
    (c.dbt_valid_to is null)                   as is_current
from customers as c
left join order_stats as s
    on c.customer_id = s.customer_id
cross join latest
