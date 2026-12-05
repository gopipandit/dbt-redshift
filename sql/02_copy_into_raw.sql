-- Run as redshift_admin. Replace arn:aws:iam::628132820939:role/service-role/AmazonRedshift-CommandsAccessRole-20251226T193428 with the role attached to the cluster, e.g.
--   arn:aws:iam::123456789012:role/redshift-s3-read-role
-- (If you set that role as the cluster default you can write IAM_ROLE DEFAULT instead.)
-- Each prefix ends with "/" so COPY loads every part file in that table's folder in parallel.
-- To load batch 2 later, run the same statements with /batch2/ in the path (raw tables are append-only).

COPY raw_shop.customers   FROM 's3://gopi-dbt-redshift-practice/shop/batch1/customers/'
    IAM_ROLE 'arn:aws:iam::628132820939:role/service-role/AmazonRedshift-CommandsAccessRole-20251226T193428' FORMAT AS PARQUET;

COPY raw_shop.products    FROM 's3://gopi-dbt-redshift-practice/shop/batch1/products/'
    IAM_ROLE 'arn:aws:iam::628132820939:role/service-role/AmazonRedshift-CommandsAccessRole-20251226T193428' FORMAT AS PARQUET;

COPY raw_shop.stores      FROM 's3://gopi-dbt-redshift-practice/shop/batch1/stores/'
    IAM_ROLE 'arn:aws:iam::628132820939:role/service-role/AmazonRedshift-CommandsAccessRole-20251226T193428' FORMAT AS PARQUET;

COPY raw_shop.orders      FROM 's3://gopi-dbt-redshift-practice/shop/batch1/orders/'
    IAM_ROLE 'arn:aws:iam::628132820939:role/service-role/AmazonRedshift-CommandsAccessRole-20251226T193428' FORMAT AS PARQUET;

COPY raw_shop.order_items FROM 's3://gopi-dbt-redshift-practice/shop/batch1/order_items/'
    IAM_ROLE 'arn:aws:iam::628132820939:role/service-role/AmazonRedshift-CommandsAccessRole-20251226T193428' FORMAT AS PARQUET;

COPY raw_shop.payments    FROM 's3://gopi-dbt-redshift-practice/shop/batch1/payments/'
    IAM_ROLE 'arn:aws:iam::628132820939:role/service-role/AmazonRedshift-CommandsAccessRole-20251226T193428' FORMAT AS PARQUET;

COPY raw_shop.web_events  FROM 's3://gopi-dbt-redshift-practice/shop/batch1/web_events/'
    IAM_ROLE 'arn:aws:iam::628132820939:role/service-role/AmazonRedshift-CommandsAccessRole-20251226T193428' FORMAT AS PARQUET;

-- ---------------------------------------------------------------------------
-- Verify: compare with the row counts printed by the generators
-- ---------------------------------------------------------------------------
SELECT 'customers' AS tbl, COUNT(*) AS row_count FROM raw_shop.customers
UNION ALL SELECT 'products',    COUNT(*) FROM raw_shop.products
UNION ALL SELECT 'stores',      COUNT(*) FROM raw_shop.stores
UNION ALL SELECT 'orders',      COUNT(*) FROM raw_shop.orders
UNION ALL SELECT 'order_items', COUNT(*) FROM raw_shop.order_items
UNION ALL SELECT 'payments',    COUNT(*) FROM raw_shop.payments
UNION ALL SELECT 'web_events',  COUNT(*) FROM raw_shop.web_events;

-- If a COPY fails, look at the details here:
-- SELECT * FROM sys_load_error_detail ORDER BY start_time DESC LIMIT 20;