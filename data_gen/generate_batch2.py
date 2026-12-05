"""Batch 2: a delta of new and changed rows, to exercise incremental models and snapshots.

What it creates (all rows are appended to the raw tables, like a CDC feed):
  customers    ~8% changed (address / loyalty tier)  + ~5% new
  products     ~10% price changes                    + ~2% new
  orders       open orders move forward (placed/shipped -> delivered/cancelled),
               ~1% of delivered orders become returned, plus ~10% new orders
  order_items  items of the new orders
  payments     status changes for updated orders, plus payments of new orders
  web_events   ~10% more events
stores has no changes, so there is no batch 2 stores file.

Run AFTER generate_dimensions.py and generate_facts.py, using the same --scale:
    python data_gen/generate_batch2.py --scale 0.1
"""
import argparse

import numpy as np
import pandas as pd
from faker import Faker

from common import (BASE_EVENTS, BASE_ORDERS, BATCH2_END, BATCH2_START, SEED, latest_by_key,
                    load_state, random_ts, read_table, reset_table, update_state, write_part)
from generate_dimensions import TIERS, build_customers, build_products
from generate_facts import generate_events, generate_orders, make_context

NEXT_TIER = {"bronze": "silver", "silver": "gold", "gold": "platinum", "platinum": "platinum"}
GROWTH = 0.10     # batch 2 is about 10% of the batch 1 volume


def customer_delta(fake, rng, seed, state):
    current = latest_by_key(read_table("batch1", "customers"), "customer_id")
    changed = current.sample(frac=0.08, random_state=seed).copy()
    n = len(changed)
    for col, fn in [("address_line", fake.street_address), ("city", fake.city),
                    ("state", fake.state_abbr), ("postal_code", fake.postcode)]:
        changed[col] = [fn() for _ in range(n)]
    upgrade = rng.random(n) < 0.5
    changed["loyalty_tier"] = np.where(upgrade, changed["loyalty_tier"].map(NEXT_TIER),
                                       changed["loyalty_tier"])
    changed["updated_at"] = random_ts(rng, n, BATCH2_START, BATCH2_END).to_numpy()

    new = build_customers(fake, rng, int(len(current) * 0.05),
                          start_id=state["max_customer_id"] + 1,
                          created_start=BATCH2_START, created_end=BATCH2_END)
    return pd.concat([changed, new], ignore_index=True), new


def product_delta(fake, rng, seed, state):
    current = latest_by_key(read_table("batch1", "products"), "product_id")
    changed = current.sample(frac=0.10, random_state=seed).copy()
    n = len(changed)
    changed["unit_price"] = (changed["unit_price"] * rng.uniform(0.75, 1.25, n)).round(2)
    changed["cost_price"] = (changed["unit_price"] * rng.uniform(0.45, 0.80, n)).round(2)
    changed["updated_at"] = random_ts(rng, n, BATCH2_START, BATCH2_END).to_numpy()

    new = build_products(fake, rng, max(int(len(current) * 0.02), 1),
                         start_id=state["max_product_id"] + 1,
                         created_start=BATCH2_START, created_end=BATCH2_END)
    return pd.concat([changed, new], ignore_index=True)


def order_updates(rng, seed):
    """Status changes for batch 1 orders, plus the matching payment changes."""
    orders = latest_by_key(read_table("batch1", "orders"), "order_id")

    open_orders = orders[orders["status"].isin(["placed", "shipped"])].copy()
    u = rng.random(len(open_orders))
    placed = open_orders["status"] == "placed"
    open_orders["status"] = np.where(
        placed, np.where(u < 0.55, "shipped", np.where(u < 0.90, "delivered", "cancelled")),
        "delivered")

    returned = orders[orders["status"] == "delivered"].sample(frac=0.01, random_state=seed).copy()
    returned["status"] = "returned"

    upd = pd.concat([open_orders, returned], ignore_index=True)
    upd["updated_at"] = random_ts(rng, len(upd), BATCH2_START, BATCH2_END).to_numpy()

    # Payments: pending/success rows of those orders follow the new order status
    pay = read_table("batch1", "payments")
    pay = pay[pay["order_id"].isin(upd["order_id"]) & pay["payment_status"].isin(["pending", "success"])]
    pay = pay.merge(upd[["order_id", "status", "updated_at"]]
                    .rename(columns={"status": "new_status", "updated_at": "new_updated_at"}),
                    on="order_id")
    new_pay_status = np.where(pay["new_status"].isin(["cancelled", "returned"]), "refunded", "success")
    pay_changed = pay[pay["payment_status"].to_numpy() != new_pay_status].copy()
    pay_changed["payment_status"] = new_pay_status[pay["payment_status"].to_numpy() != new_pay_status]
    pay_changed["updated_at"] = pay_changed["new_updated_at"]
    pay_changed = pay_changed.drop(columns=["new_status", "new_updated_at"])
    return upd, pay_changed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scale", type=float, default=0.1, help="use the same value as for batch 1")
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args()

    seed = args.seed + 1                      # different random stream than batch 1
    Faker.seed(seed)
    fake = Faker("en_US")
    rng = np.random.default_rng(seed)
    state = load_state("batch1")

    # --- dimension changes
    customers, new_customers = customer_delta(fake, rng, seed, state)
    products = product_delta(fake, rng, seed, state)
    for table, df in [("customers", customers), ("products", products)]:
        reset_table("batch2", table)
        write_part(df, "batch2", table, 0)
        print(f"{table:<12} {len(df):>9,} rows (changed + new)")

    # --- context for new facts: all customers, latest product prices
    all_customers = np.concatenate([
        read_table("batch1", "customers", ["customer_id"])["customer_id"].unique(),
        new_customers["customer_id"].unique()])
    all_products = latest_by_key(pd.concat([
        read_table("batch1", "products", ["product_id", "unit_price", "updated_at"]),
        products[["product_id", "unit_price", "updated_at"]]], ignore_index=True), "product_id")
    ctx = make_context(all_customers, all_products, rng, seed)

    # --- new orders, items and payments, then updates to existing orders and payments
    for table in ("orders", "order_items", "payments"):
        reset_table("batch2", table)
    ids = {"order": state["max_order_id"] + 1, "item": state["max_order_item_id"] + 1,
           "payment": state["max_payment_id"] + 1}
    ids, next_part = generate_orders("batch2", int(BASE_ORDERS * args.scale * GROWTH),
                                     BATCH2_START, BATCH2_END, ctx, ids)
    orders_upd, pay_upd = order_updates(rng, seed)
    write_part(orders_upd, "batch2", "orders", next_part)
    write_part(pay_upd, "batch2", "payments", next_part)
    print(f"order updates {len(orders_upd):>8,} rows | payment updates {len(pay_upd):,} rows")

    # --- events
    next_event = generate_events("batch2", int(BASE_EVENTS * args.scale * GROWTH),
                                 BATCH2_START, BATCH2_END, ctx, state["max_event_id"] + 1)
    update_state("batch2", max_order_id=ids["order"] - 1, max_order_item_id=ids["item"] - 1,
                 max_payment_id=ids["payment"] - 1, max_event_id=next_event - 1)
    print("Done. Files are in data/batch2/<table>/")


if __name__ == "__main__":
    main()