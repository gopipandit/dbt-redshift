-- Run as redshift_admin (database: analytics)
-- Column ORDER must match the parquet files exactly: COPY from Parquet maps columns by position.

CREATE SCHEMA IF NOT EXISTS raw_shop;

-- Access: data engineers read raw (dbt reads it as sources) and may create dbt schemas
GRANT CREATE ON DATABASE analytics TO GROUP redshift_de;
GRANT USAGE ON SCHEMA raw_shop TO GROUP redshift_de;
ALTER DEFAULT PRIVILEGES IN SCHEMA raw_shop GRANT SELECT ON TABLES TO GROUP redshift_de;

-- Raw tables use default (AUTO) distribution and sort keys on purpose:
-- the tuning experiments happen later on the dbt mart tables.

CREATE TABLE IF NOT EXISTS raw_shop.customers (
    customer_id     BIGINT,
    first_name      VARCHAR(100),
    last_name       VARCHAR(100),
    email           VARCHAR(256),
    phone           VARCHAR(50),
    address_line    VARCHAR(256),
    city            VARCHAR(100),
    state           VARCHAR(20),
    postal_code     VARCHAR(20),
    country         VARCHAR(10),
    birth_date      DATE,
    loyalty_tier    VARCHAR(20),
    created_at      TIMESTAMP,
    updated_at      TIMESTAMP
);

CREATE TABLE IF NOT EXISTS raw_shop.products (
    product_id      BIGINT,
    sku             VARCHAR(30),
    product_name    VARCHAR(256),
    category        VARCHAR(100),
    sub_category    VARCHAR(100),
    brand           VARCHAR(100),
    unit_price      DOUBLE PRECISION,
    cost_price      DOUBLE PRECISION,
    is_active       BOOLEAN,
    created_at      TIMESTAMP,
    updated_at      TIMESTAMP
);

CREATE TABLE IF NOT EXISTS raw_shop.stores (
    store_id        BIGINT,
    store_name      VARCHAR(200),
    store_type      VARCHAR(20),
    city            VARCHAR(100),
    state           VARCHAR(20),
    country         VARCHAR(10),
    opened_date     DATE,
    manager_name    VARCHAR(100),
    created_at      TIMESTAMP,
    updated_at      TIMESTAMP
);

CREATE TABLE IF NOT EXISTS raw_shop.orders (
    order_id              BIGINT,
    customer_id           BIGINT,
    store_id              BIGINT,
    order_ts              TIMESTAMP,
    status                VARCHAR(20),
    coupon_code           VARCHAR(30),
    shipping_city         VARCHAR(100),
    shipping_state        VARCHAR(100),
    shipping_postal_code  VARCHAR(20),
    shipping_country      VARCHAR(10),
    item_count            BIGINT,
    items_amount          DOUBLE PRECISION,
    shipping_fee          DOUBLE PRECISION,
    total_amount          DOUBLE PRECISION,
    created_at            TIMESTAMP,
    updated_at            TIMESTAMP
);

CREATE TABLE IF NOT EXISTS raw_shop.order_items (
    order_item_id   BIGINT,
    order_id        BIGINT,
    product_id      BIGINT,
    quantity        BIGINT,
    unit_price      DOUBLE PRECISION,
    discount_pct    DOUBLE PRECISION,
    line_total      DOUBLE PRECISION,
    created_at      TIMESTAMP,
    updated_at      TIMESTAMP
);

CREATE TABLE IF NOT EXISTS raw_shop.payments (
    payment_id      BIGINT,
    order_id        BIGINT,
    payment_method  VARCHAR(20),
    payment_status  VARCHAR(20),
    amount          DOUBLE PRECISION,
    payment_ts      TIMESTAMP,
    created_at      TIMESTAMP,
    updated_at      TIMESTAMP
);

CREATE TABLE IF NOT EXISTS raw_shop.web_events (
    event_id        BIGINT,
    event_ts        TIMESTAMP,
    user_id         BIGINT,
    session_id      BIGINT,
    event_type      VARCHAR(30),
    product_id      BIGINT,
    page_url        VARCHAR(256),
    device_type     VARCHAR(20),
    user_agent      VARCHAR(512),
    ip_address      VARCHAR(45),
    country_code    VARCHAR(10),
    referrer        VARCHAR(30)
);

-- Tables created by redshift_admin: make sure existing ones are readable too
GRANT SELECT ON ALL TABLES IN SCHEMA raw_shop TO GROUP redshift_de;