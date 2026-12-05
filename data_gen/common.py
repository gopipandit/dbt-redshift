"""Shared settings and helpers for the synthetic data generators."""
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------
SEED = 42
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("DATA_DIR", ROOT / "data"))

# Time windows (inclusive of the end day)
BATCH1_START, BATCH1_END = "2025-01-01", "2026-09-30"
BATCH2_START, BATCH2_END = "2026-10-01", "2026-11-30"
SIGNUP_START, SIGNUP_END = "2022-01-01", "2024-12-31"

# Sizes at scale 1.0 (use --scale to shrink or grow orders and events)
N_CUSTOMERS = 100_000
N_PRODUCTS = 5_000
N_STORES = 50
BASE_ORDERS = 5_000_000
BASE_EVENTS = 80_000_000

# Rows per parquet file (several files per table = parallel COPY)
ORDER_CHUNK = 250_000
EVENT_CHUNK = 1_000_000

SKEW_EXPONENT = 0.8     # higher = a few customers/products dominate more
ONLINE_STORE_ID = 1

# Share of rows that get deliberately bad data (so dbt tests have work to do)
DIRTY = {
    "bad_email": 0.01,
    "null_email": 0.005,
    "null_category": 0.003,
    "duplicate_dim_rows": 0.005,
    "duplicate_rows": 0.001,
    "orphan_fk": 0.001,
    "negative_amount": 0.001,
}


# --------------------------------------------------------------------------
# Parquet I/O: data/<batch>/<table>/part-0000.parquet
# --------------------------------------------------------------------------
def table_dir(batch, table):
    path = DATA_DIR / batch / table
    path.mkdir(parents=True, exist_ok=True)
    return path


def reset_table(batch, table):
    """Remove old part files so reruns never leave stale data behind."""
    for f in table_dir(batch, table).glob("*.parquet"):
        f.unlink()


def write_part(df, batch, table, part):
    path = table_dir(batch, table) / f"part-{part:04d}.parquet"
    pq.write_table(
        pa.Table.from_pandas(df, preserve_index=False),
        path,
        compression="snappy",
        coerce_timestamps="ms",          # Redshift COPY is happiest with ms/us
        allow_truncated_timestamps=True,
    )
    return len(df)


def read_table(batch, table, columns=None):
    return pd.read_parquet(table_dir(batch, table), columns=columns)


def next_part(batch, table):
    return len(list(table_dir(batch, table).glob("*.parquet")))


# --------------------------------------------------------------------------
# State file: remembers the max ids so batch 2 can continue the sequences
# --------------------------------------------------------------------------
def load_state(batch="batch1"):
    path = DATA_DIR / batch / "state.json"
    return json.loads(path.read_text()) if path.exists() else {}


def update_state(batch, **values):
    state = load_state(batch)
    state.update({k: int(v) for k, v in values.items()})
    path = DATA_DIR / batch
    path.mkdir(parents=True, exist_ok=True)
    (path / "state.json").write_text(json.dumps(state, indent=2))


# --------------------------------------------------------------------------
# Random helpers
# --------------------------------------------------------------------------
def window(start, end):
    """(start, end) as epoch seconds; the end day is included."""
    s = int(pd.Timestamp(start).timestamp())
    e = int(pd.Timestamp(end).timestamp()) + 86_400
    return s, e


def time_slice(s, e, i, k):
    """Slice i of k equal pieces of [s, e). Chunks follow time order, like real ingestion."""
    step = (e - s) / k
    return int(s + i * step), max(int(s + (i + 1) * step), int(s + i * step) + 1)


def random_ts(rng, size, start, end):
    s, e = window(start, end)
    return pd.Series(pd.to_datetime(rng.integers(s, e, size=size), unit="s"))


def skewed_sampler(ids, rng, exponent=SKEW_EXPONENT):
    """Zipf-like sampler: a few ids are picked very often (creates data skew)."""
    ids = np.asarray(ids)
    weights = 1.0 / np.arange(1, len(ids) + 1) ** exponent
    cdf = np.cumsum(weights)
    cdf /= cdf[-1]
    order = rng.permutation(len(ids))      # so "hot" ids are not simply the lowest ids

    def sample(size):
        idx = np.minimum(np.searchsorted(cdf, rng.random(size)), len(ids) - 1)
        return ids[order[idx]]

    return sample


def latest_by_key(df, key, ts_col="updated_at"):
    """Keep only the newest version of each key."""
    return df.sort_values(ts_col).drop_duplicates(key, keep="last")
