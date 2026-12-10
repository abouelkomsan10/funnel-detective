"""Convert the real-world Retailrocket e-commerce dataset into a Funnel Detective CSV.

Source (real data, NOT synthetic):
    Retailrocket recommender system dataset, events.csv
    https://www.kaggle.com/datasets/retailrocket/ecommerce-dataset
    License: CC BY-NC-SA 4.0 (attribution, non-commercial, share-alike)

Usage (from the project root, after downloading events.csv into data/real_world/raw/):
    python scripts/prepare_retailrocket.py

Steps (documented in docs/REAL_WORLD_EVALUATION.md):
1. Read events.csv and check it against the statistics published on Kaggle.
2. Draw a random sample of VISITORS (fixed seed) and keep each sampled visitor's
   complete event history, so user journeys are not broken.
3. Rename columns to the Funnel Detective schema and map event names
   view -> product_view, addtocart -> add_to_cart, transaction -> purchase.
   No events are invented: the source has no visit/landing or checkout event,
   so those stages do not exist in the output.
4. Convert Unix milliseconds to ISO 8601 UTC timestamps (millisecond precision).
5. Keep rows exactly as in the source otherwise (duplicates are left in so the
   application's validation can detect them).
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "real_world" / "raw" / "events.csv"
OUT = ROOT / "data" / "real_world" / "retailrocket_sample.csv"

SEED = 20150503            # fixed seed: first day of the dataset
VISITOR_FRACTION = 0.027   # chosen to land in the 50,000-100,000 event range
EVENT_MAP = {"view": "product_view", "addtocart": "add_to_cart", "transaction": "purchase"}
PUBLISHED = {"rows": 2_756_101, "view": 2_664_312, "addtocart": 69_332, "transaction": 22_457, "visitors": 1_407_580}
EXPECTED_SHA256 = "3745aa83238b1e6d44d8fda209807899f420084398f94ddf745f3cbcfecbf9e7"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    if not RAW.exists():
        raise SystemExit(f"Missing {RAW.relative_to(ROOT)} — download events.csv from Kaggle first (see docs).")
    digest = hashlib.sha256(RAW.read_bytes()).hexdigest()
    print(f"sha256 {digest} ({'matches' if digest == EXPECTED_SHA256 else 'DIFFERS from'} the recorded download)")

    df = pd.read_csv(RAW, dtype={"timestamp": "int64", "visitorid": "int64", "event": "string",
                                 "itemid": "int64", "transactionid": "Int64"})
    counts = df["event"].value_counts()
    checks = {"rows": len(df), "view": int(counts["view"]), "addtocart": int(counts["addtocart"]),
              "transaction": int(counts["transaction"]), "visitors": int(df["visitorid"].nunique())}
    for key, value in checks.items():
        status = "ok" if value == PUBLISHED[key] else "MISMATCH"
        print(f"  {key:12s} {value:>10,} published {PUBLISHED[key]:>10,}  {status}")
    if checks != PUBLISHED:
        raise SystemExit("The file does not match the published statistics; refusing to continue.")

    visitors = np.sort(df["visitorid"].unique())
    rng = np.random.default_rng(SEED)
    chosen = rng.choice(visitors, size=int(round(len(visitors) * VISITOR_FRACTION)), replace=False)
    sample = df[df["visitorid"].isin(set(chosen.tolist()))].copy()
    sample["source_row"] = sample.index  # original line order (0-based, header excluded)

    # Chronological order; identical timestamps keep the original file order.
    sample = sample.sort_values(["timestamp", "source_row"], kind="mergesort")
    out = pd.DataFrame({
        "user_id": "rr_" + sample["visitorid"].astype(str),
        "timestamp": pd.to_datetime(sample["timestamp"], unit="ms", utc=True).dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ").str.replace(r"\d{3}Z$", "Z", regex=True),
        "event_name": sample["event"].map(EVENT_MAP),
        "product_id": "item_" + sample["itemid"].astype(str),
        "transaction_id": sample["transactionid"].astype("string").radd("txn_"),
        "original_event": sample["event"],
    })
    assert out["event_name"].notna().all(), "unmapped event type found"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT, index=False)

    print(f"\nsampled visitors: {len(chosen):,} of {len(visitors):,} ({VISITOR_FRACTION:.1%}, seed {SEED})")
    print(f"events written:   {len(out):,} -> {OUT.relative_to(ROOT)}")
    print("event types:", out["event_name"].value_counts().to_dict())
    print("period:", out["timestamp"].min(), "->", out["timestamp"].max())
    print("exact duplicate rows kept for validation:", int(sample.drop(columns="source_row").duplicated().sum()))
    per = sample.groupby("visitorid").size()
    print("events per visitor: median", per.median(), "max", int(per.max()), "| visitors >= 100 events:",
          int((per >= 100).sum()))


if __name__ == "__main__":
    main()
