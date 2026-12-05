"""Batch 1 facts: orders, order_items, payments, web_events.

Mimesis builds pools of realistic strings (cities, URLs, user agents, IPs, coupons).
NumPy does the heavy lifting so tens of millions of rows stay fast.

Run:  python data_gen/generate_facts.py --scale 0.1
      (scale 1.0 = 5M orders, ~15M items, ~5M payments, 80M events)
"""
import argparse
import time

import numpy as np
import pandas as pd
from mimesis import Address, Internet, Text
from mimesis.locales import Locale

from common import (BASE_EVENTS, BASE_ORDERS, BATCH1_END, BATCH1_START, DIRTY, EVENT_CHUNK,
                    ONLINE_STORE_ID, ORDER_CHUNK, SEED, load_state, read_table, reset_table,
                    skewed_sampler, time_slice, update_state, window, write_part, latest_by_key)

PAY_METHODS = ["card", "upi", "netbanking", "wallet", "cod"]
PAY_P = [0.45, 0.25, 0.10, 0.12, 0.08]
EVENT_TYPES = ["page_view", "product_view", "search", "add_to_cart",
               "remove_from_cart", "checkout_start", "purchase"]
EVENT_P = [0.45, 0.25, 0.10, 0.08, 0.02, 0.06, 0.04]
PRODUCT_EVENTS = ["product_view", "add_to_cart", "remove_from_cart", "purchase"]
ANON_RATE = 0.35          # events without a user_id (NULLs on a dist key = classic skew trap)


# --------------------------------------------------------------------------
# Context: samplers and Mimesis pools shared by batch 1 and batch 2
# --------------------------------------------------------------------------
def build_pools(seed, rng):
    address = Address(locale=Locale.EN, seed=seed)
    internet = Internet(seed=seed)
    text = Text(locale=Locale.EN, seed=seed)
    ship = [(address.city(), address.state(), address.postal_code(), address.country_code())
            for _ in range(500)]
    return {
        "city": np.array([s[0] for s in ship], dtype=object),
        "state": np.array([s[1] for s in ship], dtype=object),
        "postal": np.array([s[2] for s in ship], dtype=object),
        "country": np.array([s[3] for s in ship], dtype=object),
        "coupons": np.array([f"{text.word().upper()}{rng.integers(5, 60)}" for _ in range(100)],
                            dtype=object),
        "urls": np.array(["/", "/cart", "/checkout", "/search"]
                         + [f"/{text.word()}/{text.word()}" for _ in range(2000)], dtype=object),
        "agents": np.array([internet.user_agent() for _ in range(300)], dtype=object),
        "ips": np.array([internet.ip_v4() for _ in range(50_000)], dtype=object),
        "ip_country": np.array([address.country_code() for _ in range(50_000)], dtype=object),
    }


def make_context(customer_ids, products, rng, seed):
    """products: DataFrame with product_id and unit_price (latest version of each)."""
    price_arr = np.zeros(int(products["product_id"].max()) + 1)
    price_arr[products["product_id"].to_numpy()] = products["unit_price"].to_numpy()
    return {
        "rng": rng,
        "pools": build_pools(seed, rng),
        "customer_sampler": skewed_sampler(customer_ids, rng),
        "product_sampler": skewed_sampler(products["product_id"].to_numpy(), rng),
        "price_arr": price_arr,
    }


# --------------------------------------------------------------------------
# Orders + order_items + payments (generated together so totals are consistent)
# --------------------------------------------------------------------------
def generate_orders(batch, n_orders, start, end, ctx, ids, first_part=0):
    """Writes parts for orders, order_items and payments. Returns (ids, next_part)."""
    rng, pools = ctx["rng"], ctx["pools"]
    win_s, win_e = window(start, end)
    n_chunks = max(1, int(np.ceil(n_orders / ORDER_CHUNK)))
    sizes = np.full(n_chunks, n_orders // n_chunks)
    sizes[: n_orders % n_chunks] += 1                          # equal chunks = even order density over time
    for i in range(n_chunks):
        n = int(sizes[i])
        s_i, e_i = time_slice(win_s, win_e, i, n_chunks)
        ts = np.sort(rng.integers(s_i, e_i, size=n))          # epoch seconds
        order_ids = ids["order"] + np.arange(n)
        ids["order"] += n

        # --- status and last-update time depend on order age at the end of the window
        u = rng.random(n)
        status = np.where(u < 0.07, "cancelled", np.where(u < 0.12, "returned", "delivered")).astype(object)
        age_days = (win_e - ts) / 86_400
        status[(age_days < 3) & (status != "cancelled")] = "placed"
        status[(age_days >= 3) & (age_days < 7) & (status == "delivered")] = "shipped"
        delay = np.select(
            [status == "placed", status == "shipped", status == "delivered",
             status == "cancelled", status == "returned"],
            [0, rng.integers(3_600, 2 * 86_400, n), rng.integers(3 * 86_400, 7 * 86_400, n),
             rng.integers(600, 6 * 3_600, n), rng.integers(8 * 86_400, 14 * 86_400, n)])
        updated_ts = np.minimum(ts + delay, win_e)

        # --- items
        n_items = rng.choice([1, 2, 3, 4, 5, 6], size=n, p=[0.18, 0.24, 0.24, 0.18, 0.10, 0.06])
        order_idx = np.repeat(np.arange(n), n_items)
        m = order_idx.size
        pid = ctx["product_sampler"](m)
        qty = rng.choice([1, 2, 3, 4, 5], size=m, p=[0.60, 0.20, 0.10, 0.06, 0.04])
        price = ctx["price_arr"][pid]
        disc = rng.choice([0.0, 0.05, 0.10, 0.20], size=m, p=[0.70, 0.15, 0.10, 0.05])
        line_total = np.round(qty * price * (1 - disc), 2)
        items_amount = np.round(np.bincount(order_idx, weights=line_total, minlength=n), 2)
        shipping_fee = rng.choice([0.0, 4.99, 9.99], size=n, p=[0.5, 0.3, 0.2])
        total_amount = np.round(items_amount + shipping_fee, 2)

        order_dt = pd.to_datetime(ts, unit="s")
        items = pd.DataFrame({
            "order_item_id": ids["item"] + np.arange(m),
            "order_id": order_ids[order_idx],
            "product_id": pid,
            "quantity": qty,
            "unit_price": price,
            "discount_pct": disc,
            "line_total": line_total,
            "created_at": order_dt[order_idx],
            "updated_at": order_dt[order_idx],
        })
        ids["item"] += m

        # --- orders
        online = rng.random(n) < 0.6
        store_id = np.where(online, ONLINE_STORE_ID, rng.integers(2, 51, n))
        ship_idx = rng.integers(0, len(pools["city"]), n)
        has_coupon = rng.random(n) < 0.3
        orders = pd.DataFrame({
            "order_id": order_ids,
            "customer_id": ctx["customer_sampler"](n),
            "store_id": store_id,
            "order_ts": order_dt,
            "status": status,
            "coupon_code": np.where(has_coupon, pools["coupons"][rng.integers(0, 100, n)], None),
            "shipping_city": pools["city"][ship_idx],
            "shipping_state": pools["state"][ship_idx],
            "shipping_postal_code": pools["postal"][ship_idx],
            "shipping_country": pools["country"][ship_idx],
            "item_count": n_items,
            "items_amount": items_amount,
            "shipping_fee": shipping_fee,
            "total_amount": total_amount,
            "created_at": order_dt,
            "updated_at": pd.to_datetime(updated_ts, unit="s"),
        })

        # --- payments: one per order, plus a failed first attempt for ~5% of orders
        u2 = rng.random(n)
        pay_status = np.where(
            status == "cancelled", np.where(u2 < 0.6, "refunded", "failed"),
            np.where(status == "returned", "refunded",
                     np.where(status == "placed", np.where(u2 < 0.3, "pending", "success"), "success"))
        ).astype(object)
        pay_ts = ts + rng.integers(5, 600, n)
        main_pay = pd.DataFrame({
            "order_id": order_ids,
            "payment_method": rng.choice(PAY_METHODS, size=n, p=PAY_P),
            "payment_status": pay_status,
            "amount": total_amount,
            "payment_ts": pd.to_datetime(pay_ts, unit="s"),
            "created_at": pd.to_datetime(pay_ts, unit="s"),
            "updated_at": pd.to_datetime(np.where(pay_status == "refunded", updated_ts, pay_ts), unit="s"),
        })
        retry = rng.random(n) < 0.05
        k = int(retry.sum())
        retry_ts = pd.to_datetime(ts[retry] + rng.integers(1, 5, k), unit="s")
        retry_pay = pd.DataFrame({
            "order_id": order_ids[retry],
            "payment_method": rng.choice(PAY_METHODS, size=k, p=PAY_P),
            "payment_status": "failed",
            "amount": total_amount[retry],
            "payment_ts": retry_ts,
            "created_at": retry_ts,
            "updated_at": retry_ts,
        })
        payments = pd.concat([main_pay, retry_pay], ignore_index=True).sort_values("payment_ts")
        payments.insert(0, "payment_id", ids["payment"] + np.arange(len(payments)))
        ids["payment"] += len(payments)

        # --- dirty data on orders only: orphan customers, negative totals, duplicate rows
        orphan = rng.random(n) < DIRTY["orphan_fk"]
        orders.loc[orphan, "customer_id"] = 9_000_000 + rng.integers(0, 1_000, int(orphan.sum()))
        negative = rng.random(n) < DIRTY["negative_amount"]
        orders.loc[negative, "total_amount"] = -orders.loc[negative, "total_amount"]
        dups = orders[rng.random(n) < DIRTY["duplicate_rows"]]
        orders = pd.concat([orders, dups], ignore_index=True)

        part = first_part + i
        write_part(orders, batch, "orders", part)
        write_part(items, batch, "order_items", part)
        write_part(payments, batch, "payments", part)
        print(f"  [{batch}] orders chunk {i + 1}/{n_chunks}: {len(orders):,} orders, "
              f"{len(items):,} items, {len(payments):,} payments")
    return ids, first_part + n_chunks


# --------------------------------------------------------------------------
# Web events (largest table)
# --------------------------------------------------------------------------
def generate_events(batch, n_events, start, end, ctx, next_event_id):
    rng, pools = ctx["rng"], ctx["pools"]
    win_s, win_e = window(start, end)
    n_chunks = max(1, int(np.ceil(n_events / EVENT_CHUNK)))
    reset_table(batch, "web_events")
    sizes = np.full(n_chunks, n_events // n_chunks)
    sizes[: n_events % n_chunks] += 1
    for i in range(n_chunks):
        n = int(sizes[i])
        s_i, e_i = time_slice(win_s, win_e, i, n_chunks)
        ts = np.sort(rng.integers(s_i, e_i, size=n))
        etype = rng.choice(EVENT_TYPES, size=n, p=EVENT_P)
        anonymous = rng.random(n) < ANON_RATE
        no_product = ~np.isin(etype, PRODUCT_EVENTS)
        ip_idx = rng.integers(0, len(pools["ips"]), n)
        df = pd.DataFrame({
            "event_id": next_event_id + np.arange(n),
            "event_ts": pd.to_datetime(ts, unit="s"),
            "user_id": pd.Series(ctx["customer_sampler"](n), dtype="Int64").mask(anonymous),
            # ~5 events per session; ids never collide because they start at the event id
            "session_id": next_event_id + rng.integers(0, max(n // 5, 1), n),
            "event_type": etype.astype(object),
            "product_id": pd.Series(ctx["product_sampler"](n), dtype="Int64").mask(no_product),
            "page_url": pools["urls"][rng.integers(0, len(pools["urls"]), n)],
            "device_type": rng.choice(["mobile", "desktop", "tablet"], size=n, p=[0.62, 0.33, 0.05]),
            "user_agent": pools["agents"][rng.integers(0, len(pools["agents"]), n)],
            "ip_address": pools["ips"][ip_idx],
            "country_code": pools["ip_country"][ip_idx],
            "referrer": rng.choice(["direct", "google", "facebook", "instagram", "email", "affiliate"],
                                   size=n, p=[0.35, 0.30, 0.10, 0.10, 0.10, 0.05]),
        })
        next_event_id += n
        write_part(df, batch, "web_events", i)
        print(f"  [{batch}] events chunk {i + 1}/{n_chunks}: {len(df):,} rows")
    return next_event_id


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scale", type=float, default=0.1, help="1.0 = 5M orders / 80M events")
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args()

    rng = np.random.default_rng(args.seed)
    state = load_state("batch1")
    customers = read_table("batch1", "customers", ["customer_id"])["customer_id"].unique()
    products = latest_by_key(read_table("batch1", "products", ["product_id", "unit_price", "updated_at"]),
                             "product_id")
    ctx = make_context(customers, products, rng, args.seed)
    ids = {"order": 1, "item": 1, "payment": 1}

    for table in ("orders", "order_items", "payments"):
        reset_table("batch1", table)

    t0 = time.time()
    ids, _ = generate_orders("batch1", int(BASE_ORDERS * args.scale), BATCH1_START, BATCH1_END, ctx, ids)
    next_event = generate_events("batch1", int(BASE_EVENTS * args.scale), BATCH1_START, BATCH1_END,
                                 ctx, 1)
    update_state("batch1", max_order_id=ids["order"] - 1, max_order_item_id=ids["item"] - 1,
                 max_payment_id=ids["payment"] - 1, max_event_id=next_event - 1)
    print(f"Done in {time.time() - t0:.0f}s. Files are in data/batch1/<table>/")


if __name__ == "__main__":
    main()