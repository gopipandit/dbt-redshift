-- Grain: one row per day.
select
    order_date,
    count(*)                                                   as orders,
    count(distinct customer_id)                                as customers,
    sum(total_amount)                                          as gross_revenue,
    sum(net_revenue)                                           as net_revenue,
    sum(case when status = 'cancelled' then 1 else 0 end)      as cancelled_orders,
    sum(case when status = 'returned'  then 1 else 0 end)      as returned_orders,
    sum(case when has_coupon then 1 else 0 end)                as orders_with_coupon,
    cast(sum(net_revenue) / nullif(sum(case when net_revenue > 0 then 1 else 0 end), 0)
         as numeric(12, 2))                                    as avg_order_value
from {{ ref('fct_orders') }}
group by order_date
