# Real-world data — Retailrocket e-commerce events

This folder holds a **real-world** (not synthetic) e-commerce clickstream sample used to evaluate Funnel Detective. The data files are **not committed** to this repository (see licensing below); recreate them with the steps here.

## Source and license

- **Dataset:** Retailrocket recommender system dataset — `events.csv`
- **Publisher:** Retailrocket (Kaggle creator: Roman Zykov) — https://www.kaggle.com/datasets/retailrocket/ecommerce-dataset
- **Origin:** behaviour data "collected from a real-world ecommerce website" over 4.5 months; all values hashed for confidentiality (per the Kaggle description).
- **License:** [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) — attribution required, non-commercial use only, derivatives under the same license.
- **Attribution:** "Retailrocket recommender system dataset" by Retailrocket, Kaggle, CC BY-NC-SA 4.0. The sample `retailrocket_sample.csv` is a derived work (sampled, renamed columns, mapped event names) and is distributed — if at all — under CC BY-NC-SA 4.0, not under this project's MIT license.

## Recreate

1. Download `events.csv` from the Kaggle page above (Kaggle's API also served it without sign-in on 2026-12-10:
   `https://www.kaggle.com/api/v1/datasets/download/retailrocket/ecommerce-dataset/events.csv`, a zip containing `events.csv`).
2. Put it in `data/real_world/raw/events.csv` (expected SHA-256 `3745aa83238b1e6d44d8fda209807899f420084398f94ddf745f3cbcfecbf9e7`, 94,237,913 bytes).
3. Run `python scripts/prepare_retailrocket.py` → `data/real_world/retailrocket_sample.csv`.

## Columns of `retailrocket_sample.csv`

| Column | Meaning | Source field |
|---|---|---|
| `user_id` | `rr_` + visitor id | `visitorid` |
| `timestamp` | ISO 8601 UTC, milliseconds | `timestamp` (Unix ms) |
| `event_name` | `product_view` / `add_to_cart` / `purchase` | `event` = `view` / `addtocart` / `transaction` |
| `product_id` | `item_` + item id | `itemid` |
| `transaction_id` | `txn_` + transaction id (purchases only) | `transactionid` |
| `original_event` | event name as in the source | `event` |

Not available in the source and **not invented**: visit/landing events, checkout events, sessions, device, country, traffic source, experiment groups, revenue.
