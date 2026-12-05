# dbt + Amazon Redshift: E-commerce Analytics Warehouse

A hands-on practice project to learn **dbt in depth** and to explore **Amazon Redshift** operations and performance tuning. All data is synthetic, generated with **Python Faker** and **Mimesis**.

> Goal: build an end-to-end ELT pipeline the way it is done in production, and document the design decisions and performance experiments along the way.

---

## Architecture

```
┌──────────────────┐   ┌──────────┐   COPY   ┌───────────────────────────────────────────────┐
│ Python generators│──▶│ S3 bucket│─────────▶│                 Amazon Redshift               │
│ Faker + Mimesis  │   │ (parquet/│          │                                               │
│ (batch 1, batch 2)│  │  csv.gz) │          │  raw_shop  ──dbt──▶  staging ──▶ intermediate │
└──────────────────┘   └──────────┘          │                                   │           │
                                             │                                   ▼           │
                                             │                            marts (facts/dims) │
                                             └───────────────────────────────────────────────┘
```

**Pattern: ELT.** Data is extracted (generated) and loaded as-is into Redshift. All transformations happen inside Redshift using dbt.

| Layer | Schema | Built by | Purpose |
|---|---|---|---|
| Raw | `raw_shop` | Python + `COPY` (not dbt) | Untouched source data, loaded in batches. dbt reads it as `sources`. |
| Staging | `staging` | dbt (views) | 1:1 with raw tables. Rename, cast, deduplicate, light cleaning. |
| Intermediate | `intermediate` | dbt (ephemeral/tables) | Joins and business logic shared by several marts. |
| Marts | `marts` | dbt (tables/incremental) | Analytics-ready facts and dimensions for the BI layer. |

Environments: `dev` target writes to `dev_shop*` schemas, `prod` target to `prod_shop*` schemas.

---

## Tech stack

- **Amazon Redshift** (provisioned cluster)
- **dbt Core** with the `dbt-redshift` adapter
- **Python 3.11**: Faker, Mimesis, pandas, pyarrow, boto3
- **Amazon S3** for staging files before `COPY`
- **Git/GitHub** for version control

---

## Source data model (synthetic)

| Table | Approx. size | Generator | Notes |
|---|---|---|---|
| `customers` | 100k | Faker | Includes attributes that change between batches (address, tier) for SCD2 |
| `products` | 5k | Faker | Category hierarchy, price changes |
| `stores` | 50 | Faker | Small dimension |
| `orders` | 5M | Mimesis | Skewed: a few customers place most orders |
| `order_items` | 15M | Mimesis | Order line items |
| `payments` | 5M | Mimesis | Multiple payment methods |
| `web_events` | 50-100M | Mimesis | Clickstream; largest table, used for tuning experiments |

**Deliberate data quality issues** (so dbt tests have something to catch): nulls, duplicate keys, orphan foreign keys, malformed emails, negative amounts.

**Two batches:** batch 1 is the initial load. Batch 2 contains new rows plus updates to existing rows (`updated_at` changed), which drives incremental models and snapshots.

---

## Repository structure

```
dbt-redshift/
├── README.md
├── .gitignore
├── data_gen/                  # Python data generators
│   ├── generate_dimensions.py # Faker: customers, products, stores
│   ├── generate_facts.py      # Mimesis: orders, items, payments, events
│   └── generate_batch2.py     # new + updated rows for incremental/snapshots
├── sql/
│   ├── 01_create_raw_tables.sql   # DDL for raw_shop
│   └── 02_copy_into_raw.sql       # COPY commands from S3
├── data/                      # generated files (gitignored)
└── shop_dwh/                  # dbt project
    ├── dbt_project.yml
    ├── models/
    │   ├── staging/
    │   ├── intermediate/
    │   └── marts/
    ├── snapshots/
    ├── seeds/
    ├── macros/
    └── tests/
```

---

## Setup

```bash
# 1. Clone and create the environment
git clone https://github.com/gopipandit/dbt-redshift.git
cd dbt-redshift
conda create -n dbt_rs python=3.11 -y
conda activate dbt_rs
pip install dbt-redshift faker mimesis pandas pyarrow boto3

# 2. Configure the dbt profile (stored outside the repo)
#    Windows: C:\Users\<you>\.dbt\profiles.yml
#    Profile name: shop_dwh  (see dbt_project.yml)

# 3. Verify the connection
cd shop_dwh
dbt debug
```

Example `profiles.yml` (never commit this file):

```yaml
shop_dwh:
  target: dev
  outputs:
    dev:
      type: redshift
      host: <cluster-endpoint-hostname-only>
      port: 5439
      user: <user>
      password: "<password>"
      dbname: analytics
      schema: dev_shop
      threads: 4
      connect_timeout: 30
```

> Note: `host` must be the hostname only, without the port or database name from the JDBC URL.

---

## How to run

```bash
# Generate data
python data_gen/generate_dimensions.py
python data_gen/generate_facts.py

# Load into Redshift (upload to S3, then run sql/02_copy_into_raw.sql)

# Build the warehouse
cd shop_dwh
dbt deps
dbt seed
dbt run
dbt test
dbt snapshot
dbt docs generate && dbt docs serve
```

---

## dbt topics covered

- [ ] Sources and source freshness
- [ ] Staging / intermediate / marts layering and naming conventions
- [ ] `ref()`, `source()`, Jinja, custom macros, `dbt_utils`
- [ ] Materializations: view, table, ephemeral, incremental
- [ ] Incremental strategies on Redshift: `merge`, `delete+insert`, `append`
- [ ] Snapshots (SCD Type 2)
- [ ] Seeds
- [ ] Generic tests, singular tests, unit tests
- [ ] Model contracts and constraints
- [ ] Hooks (pre/post) and `grants` config
- [ ] Tags, selectors, node selection syntax
- [ ] Custom `generate_schema_name` macro (clean schema names per environment)
- [ ] Documentation and lineage (`dbt docs`)
- [ ] Slim CI concepts: `state:modified+`, `--defer`

## Redshift topics covered

- [ ] Loading with `COPY` (S3, IAM role, manifest, error handling via `STL_LOAD_ERRORS`)
- [ ] Distribution styles: `EVEN`, `KEY`, `ALL`, `AUTO`
- [ ] Sort keys: compound vs interleaved
- [ ] Compression encodings
- [ ] `EXPLAIN` plans and data redistribution (`DS_DIST_*`)
- [ ] System tables/views: `SVV_TABLE_INFO`, `SVL_QUERY_REPORT`, `SYS_QUERY_HISTORY`
- [ ] `VACUUM` and `ANALYZE`, automatic table optimization
- [ ] Materialized views vs dbt tables, late-binding views
- [ ] Workload management (WLM) and concurrency scaling
- [ ] Users, groups and grants (data engineers: build, analysts: read-only on marts)
- [ ] Spectrum / datashares (stretch)

---

## Performance experiments

Each experiment builds the same table with different physical design and records the results.

| # | Table | Change | Query | Before | After | Why |
|---|---|---|---|---|---|---|
| 1 | `fct_orders` | `EVEN` to `KEY (customer_id)` | orders join customers | | | |
| 2 | `fct_order_items` | add sort key `order_date` | date range filter | | | |
| 3 | `web_events` | check skew, change dist key | aggregation by user | | | |
| 4 | | | | | | |

---

## Key design decisions

- **ELT over ETL:** Redshift does the heavy lifting, dbt manages SQL transformations, tests and lineage.
- **Raw data stays untouched:** easy to reload, audit and replay.
- **Staging is views, marts are tables/incremental:** cheap to maintain at the staging layer, fast for consumers.
- **Skewed synthetic data on purpose:** makes distribution key choices visible in query plans.
- **Credentials live outside the repo:** `profiles.yml` is stored in the user's `.dbt` folder.

---

## Status

- [x] Git repository
- [x] dbt project initialised
- [ ] Redshift connection verified (`dbt debug`)
- [ ] Raw tables created
- [ ] Data generators
- [ ] Load batch 1
- [ ] Staging models and tests
- [ ] Marts
- [ ] Incremental models and snapshots (batch 2)
- [ ] Performance tuning experiments
- [ ] Docs and final write-up

---

## Author

[Gopinath Pandit](https://www.linkedin.com/in/gopipandit/)