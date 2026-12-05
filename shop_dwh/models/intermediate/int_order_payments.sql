-- One row per order summarising its payment attempts (ephemeral: inlined into fct_orders).
with payments as (
    select * from {{ ref('stg_payments') }}
),

latest as (
    select
        order_id,
        payment_method,
        payment_status,
        row_number() over (partition by order_id order by payment_ts desc) as rn
    from payments
),

summary as (
    select
        order_id,
        count(*)                                                          as payment_attempts,
        sum(case when payment_status = 'failed'   then 1      else 0 end) as failed_attempts,
        sum(case when payment_status = 'success'  then amount else 0 end) as amount_paid,
        sum(case when payment_status = 'refunded' then amount else 0 end) as amount_refunded
    from payments
    group by order_id
)

select
    summary.order_id,
    summary.payment_attempts,
    summary.failed_attempts,
    summary.amount_paid,
    summary.amount_refunded,
    latest.payment_method,
    latest.payment_status as final_payment_status
from summary
inner join latest
    on summary.order_id = latest.order_id
   and latest.rn = 1
