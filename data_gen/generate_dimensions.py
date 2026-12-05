"""Batch 1 dimensions with Faker: customers, products, stores.

Run:  python data_gen/generate_dimensions.py
"""
import argparse
import re
import time

import numpy as np
import pandas as pd
from faker import Faker

from common import (BATCH1_START, DIRTY, N_CUSTOMERS, N_PRODUCTS, N_STORES, SEED,
                    SIGNUP_END, SIGNUP_START, random_ts, reset_table, update_state,
                    write_part)

TIERS = ["bronze", "silver", "gold", "platinum"]
TIER_P = [0.55, 0.28, 0.13, 0.04]

CATALOG = {
    "Electronics": ["Mobiles", "Laptops", "Headphones", "Cameras", "Smart Home"],
    "Fashion": ["Men's Clothing", "Women's Clothing", "Footwear", "Accessories"],
    "Home & Kitchen": ["Cookware", "Furniture", "Decor", "Appliances"],
    "Beauty": ["Skincare", "Makeup", "Haircare"],
    "Sports": ["Fitness", "Outdoor", "Cycling"],
    "Books": ["Fiction", "Non-fiction", "Education"],
}


def build_customers(fake, rng, n, start_id=1, created_start=SIGNUP_START, created_end=SIGNUP_END):
    rows = []
    for cid in range(start_id, start_id + n):
        first, last = fake.first_name(), fake.last_name()
        handle = f"{re.sub(r'[^a-z]', '', first.lower())}.{re.sub(r'[^a-z]', '', last.lower())}"
        rows.append({
            "customer_id": cid,
            "first_name": first,
            "last_name": last,
            "email": f"{handle}{cid}@{fake.free_email_domain()}",
            "phone": fake.phone_number(),
            "address_line": fake.street_address(),
            "city": fake.city(),
            "state": fake.state_abbr(),
            "postal_code": fake.postcode(),
            "country": "US",
            "birth_date": fake.date_of_birth(minimum_age=18, maximum_age=80),
        })
    df = pd.DataFrame(rows)
    df["loyalty_tier"] = rng.choice(TIERS, size=n, p=TIER_P)
    df["created_at"] = random_ts(rng, n, created_start, created_end)
    df["updated_at"] = df["created_at"]

    # Dirty data: malformed / missing emails and duplicate rows (newer version of same id)
    bad = rng.random(n) < DIRTY["bad_email"]
    df.loc[bad, "email"] = df.loc[bad, "email"].str.replace("@", "", regex=False)
    df.loc[rng.random(n) < DIRTY["null_email"], "email"] = None
    dups = df[rng.random(n) < DIRTY["duplicate_dim_rows"]].copy()
    dups["updated_at"] = dups["updated_at"] + pd.Timedelta(days=1)
    return pd.concat([df, dups], ignore_index=True)


def build_products(fake, rng, n, start_id=1, created_start=SIGNUP_START, created_end=SIGNUP_END):
    brands = [f"{fake.last_name()} {rng.choice(['Co', 'Labs', 'Works', 'Studio', 'Group'])}"
              for _ in range(150)]
    categories = list(CATALOG)
    rows = []
    for pid in range(start_id, start_id + n):
        category = categories[rng.integers(len(categories))]
        subs = CATALOG[category]
        sub = subs[rng.integers(len(subs))]
        brand = brands[rng.integers(len(brands))]
        rows.append({
            "product_id": pid,
            "sku": f"SKU-{pid:07d}",
            "product_name": f"{brand} {fake.word().title()} {sub}",
            "category": category,
            "sub_category": sub,
            "brand": brand,
        })
    df = pd.DataFrame(rows)
    price = np.clip(rng.lognormal(3.5, 0.9, n), 2, 2000).round(2)
    df["unit_price"] = price
    df["cost_price"] = (price * rng.uniform(0.45, 0.80, n)).round(2)
    df["is_active"] = True
    df["created_at"] = random_ts(rng, n, created_start, created_end)
    df["updated_at"] = df["created_at"]
    df.loc[rng.random(n) < DIRTY["null_category"], "category"] = None
    return df


def build_stores(fake, rng, n):
    rows = [{"store_id": 1, "store_name": "Online Store", "store_type": "online",
             "city": None, "state": None, "country": "US",
             "opened_date": pd.Timestamp("2021-06-01").date(), "manager_name": fake.name()}]
    for sid in range(2, n + 1):
        rows.append({
            "store_id": sid,
            "store_name": f"{fake.city()} {rng.choice(['Mall', 'Central', 'Outlet', 'Express'])}",
            "store_type": "physical",
            "city": fake.city(),
            "state": fake.state_abbr(),
            "country": "US",
            "opened_date": fake.date_between(start_date="-5y", end_date="-1y"),
            "manager_name": fake.name(),
        })
    df = pd.DataFrame(rows)
    df["created_at"] = pd.Timestamp(BATCH1_START)
    df["updated_at"] = df["created_at"]
    return df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--customers", type=int, default=N_CUSTOMERS)
    ap.add_argument("--products", type=int, default=N_PRODUCTS)
    ap.add_argument("--stores", type=int, default=N_STORES)
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args()

    Faker.seed(args.seed)
    fake = Faker("en_US")
    rng = np.random.default_rng(args.seed)

    for table, builder, n in [("customers", build_customers, args.customers),
                              ("products", build_products, args.products),
                              ("stores", build_stores, args.stores)]:
        t0 = time.time()
        df = builder(fake, rng, n)
        reset_table("batch1", table)
        write_part(df, "batch1", table, 0)
        print(f"{table:<10} {len(df):>9,} rows  ({time.time() - t0:.1f}s)")

    update_state("batch1", max_customer_id=args.customers, max_product_id=args.products,
                 max_store_id=args.stores)


if __name__ == "__main__":
    main()