-- Singular test: each natural key in an SCD2 dimension must have at most one current row.
select 'dim_customers' as model_name, customer_id as natural_key, count(*) as current_rows
from {{ ref('dim_customers') }}
where is_current
group by customer_id
having count(*) > 1

union all

select 'dim_products' as model_name, product_id as natural_key, count(*) as current_rows
from {{ ref('dim_products') }}
where is_current
group by product_id
having count(*) > 1
