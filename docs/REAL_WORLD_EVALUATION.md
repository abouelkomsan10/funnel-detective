# Real-World Evaluation — Retailrocket E-commerce Events

Funnel Detective was tested on **real-world** clickstream data (not synthetic). All figures below were produced by the application and confirmed by an independent recomputation (`scripts/verify_real_world.py`, output in [results/real_world_results.md](results/real_world_results.md)). Run date: 2026-12-10.

> Data: "Retailrocket recommender system dataset" by Retailrocket (Kaggle), licensed [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The data files are not included in this repository; see [data/real_world/README.md](../data/real_world/README.md) to recreate them.

## 1. Dataset selection

| Candidate | Real? | License (from Kaggle's API metadata) | IDs | Events | Size | Decision |
|---|---|---|---|---|---|---|
| **Retailrocket** (`retailrocket/ecommerce-dataset`) | yes — "collected from a real-world ecommerce website", values hashed | CC BY-NC-SA 4.0 | visitor id | view, addtocart, transaction | events.csv 94 MB | **chosen** |
| OTTO (`otto/recsys-dataset`) | yes — otto.de web shop and app | CC BY 4.0 | session id only | clicks, carts, orders | 750 MB (test) / 11.3 GB (train) | not chosen: no user id, test sessions are truncated, download too large |
| REES46 multi-category store | yes | not confirmed | user id | view, cart, purchase | ~9 GB | not chosen: license not confirmed |

Retailrocket was chosen because it has visitor-level IDs (needed for user funnels and retention), a 4.5-month period, the three funnel events, a clear license, and a manageable size.

### Authenticity and license checks

- Downloaded on 2026-12-10 from Kaggle's official API endpoint `https://www.kaggle.com/api/v1/datasets/download/retailrocket/ecommerce-dataset/events.csv` (served without sign-in as a zip containing only `events.csv`).
- File size **94,237,913 bytes**, identical to Kaggle's metadata. SHA-256 `3745aa83…bf9e7` (full hash in the data README).
- Every statistic published in the Kaggle description matched exactly: **2,756,101 events** (2,664,312 views, 69,332 add-to-carts, 22,457 transactions) and **1,407,580 visitors**.
- License: CC BY-NC-SA 4.0 — non-commercial use with attribution and share-alike. This evaluation is non-commercial (academic portfolio). Because the license differs from this project's MIT license, the data and the derived sample are **not committed**; only aggregate results, scripts and documentation are.

## 2. Preprocessing (`scripts/prepare_retailrocket.py`)

1. **Verification** — the script refuses to run unless the file matches the published statistics.
2. **Sampling by visitor, not by event** — a random 2.7% of visitors (seed 20150503) was drawn and **each sampled visitor's complete history kept**, so journeys stay intact. Result: **38,005 visitors, 75,342 events**, 2015-05-03 → 2015-09-18 (UTC).
3. **Schema conversion** — `visitorid → user_id` (prefixed `rr_`), Unix-ms `timestamp → ISO 8601 UTC` with milliseconds, `itemid → product_id`, `transactionid → transaction_id` (kept for traceability), original event name kept in `original_event`.
4. **Event mapping** — `view → product_view`, `addtocart → add_to_cart`, `transaction → purchase`.
5. **Nothing invented** — the source has **no visit/landing, checkout, session, device, country, traffic-source, experiment or revenue data**, and none was created. The 460 exact duplicate rows of the source (9 in the sample) were left in so the application's validation could find them.

### Representativeness of the sample

| Measure | Full dataset | Sample |
|---|---|---|
| Share of view / add-to-cart / transaction events | 96.7% / 2.5% / 0.8% | 96.8% / 2.4% / 0.8% |
| Visitors who ever added to cart | 2.7% | 2.7% |
| Visitors who ever purchased | 0.8% | 0.8% |

## 3. Testing in the application

The CSV was uploaded through the Data Upload page (served to the page from a local file; nothing left the computer). Columns were mapped automatically; the funnel was set from the most frequent events because no built-in template matches (the E-commerce template needs `visit` and `checkout`, which do not exist here).

| Feature | Supported by this data? | Result |
|---|---|---|
| Upload, mapping, validation | yes | 75,342 rows → **75,333 valid** (9 exact duplicates), 38,005 users, 3 event types, 0 invalid timestamps |
| Funnel analysis | yes (3 stages) | see §4 |
| Bottleneck detection | yes | highest drop-off and largest loss: product_view → add_to_cart; no slow step; no significant trend change |
| Segmentation | only *new vs returning* (no device/country/source in the source) | works; see limitations |
| Retention | yes | Day 1/7/14/30 with censoring; weekly cohorts |
| A/B testing from data | **no** — no experiment groups | the page says so, no error |
| Smart insights | yes (3 rules apply) | see §4 |
| HTML report and CSV export | yes | report numbers match the screen; files are **not** labelled synthetic; A/B section "not available" |

Screenshots (genuine, from this run): [funnel](screenshots/real_world_01_funnel.jpg) · [naive vs sequential](screenshots/real_world_02_naive_vs_sequential.jpg) · [retention](screenshots/real_world_03_retention.jpg).

### Bug found with real data and fixed

Without an `event_id` column, the validator treated rows with the same user, timestamp and event name as duplicates. In this data, one order logs **one purchase row per item at the same millisecond**, so 57 real events (50 purchases of different items, 7 simultaneous views of different products) were wrongly removed — 8.5% of purchase events. User-level funnel counts were not affected, but event volumes and the cleaned-data export were. The duplicate key now also includes `product_id`/`page_url` when present (`core/validation.py`), with a new unit test. The figures in this document are from the fixed version.

## 4. Results (7-day conversion window, counted by user)

| Transition | Entered | Converted | Conversion | Drop-off | Lost | Median time |
|---|---|---|---|---|---|---|
| product_view → add_to_cart | 37,906 | 881 | 2.3% | **97.7%** | **37,025** | 3.3 min |
| add_to_cart → purchase | 881 | 267 | 30.3% | 69.7% | 614 | 6.5 min |

- **Overall conversion** product_view → purchase: **267 / 37,906 = 0.7%**; median time to convert 22.1 min (mean 12h 43m, pulled up by slow buyers).
- Without a window: 37,906 → 889 → 268 — the 7-day window excludes 8 add-to-carts and 1 purchase that happened later.
- **Naive vs sequential:** counting users who ever did an event, regardless of order, gives 1,022 add-to-cart users (2.7%) and 306 buyers (0.8%) instead of 881 (2.3%) and 267 (0.7%). On real data the naive method overstates cart conversion by 16% (relative).
- 99 sampled visitors have no logged product view and therefore never enter the funnel: 87 only added to cart, 7 added to cart and purchased, 5 only purchased. This points to untracked views (e.g. views before the data period or from another channel) and is a property of the source data.
- **Retention (exact day N, any event):** Day 1 **2.8%** (1,050 / 37,986 eligible), Day 7 0.6% (225 / 36,692), Day 14 0.3% (116 / 34,840), Day 30 0.2% (54 / 30,924).
- **Week-1 cohort retention declined** from 2.5% (earlier cohorts, n = 15,855) to 1.7% (later cohorts, n = 19,206), p < 0.0001.
- **Insights generated:** (1) high drop-off product_view → add_to_cart (high); (2) week-1 retention declining in newer cohorts (high); (3) data-quality issues handled, 9 rows (low).

### Interpretation

- The dominant loss is between viewing and adding to cart: 97.7% of viewers never add anything. Once something is in the cart, 30% buy within a week, typically within minutes.
- These are observations about behaviour. The data cannot say *why* (no device, source, page or price data), so the insight's explanations remain hypotheses.

## 5. Independent verification

`scripts/verify_real_world.py` recomputed the results without the application's analysis code: an exhaustive per-user search for the funnel with the 7-day window, plain pandas for cleaning and naive counts, brute-force sets for retention, and statsmodels for the cohort test. **15 of 15 figures match exactly** (row counts, users, funnel with and without window, all three medians, naive counts, Day 1/7/14/30 retention, week-1 trend and its significance).

During verification, the first run of the *verification script* disagreed on the 7-day funnel; the cause was a unit error in the script (pandas 3 parsed the timestamps at millisecond resolution), not in the application. After fixing the script, all figures matched.

## 6. Limitations

- **Funnel coverage:** no visit/landing or checkout events, so the funnel starts at product view and cannot show checkout friction. These events were deliberately not invented.
- **Visitor IDs** are cookie-like identifiers: one person on two devices counts twice; shared devices merge people.
- **No segmentation attributes** (device, country, source) and **no experiments**, so device/source insights and A/B-from-data are not applicable.
- **New vs returning** shows 0.6% vs 34.1%, but the returning group is tiny (88, flagged *small*) and, by the attribution rule (funnel starts on a later day), largely consists of people who came back to buy. It is descriptive, not evidence of an effect.
- **Retention decline** could reflect seasonality, a change in traffic mix or tracking in 2015; the data cannot distinguish these.
- **Sample:** 2.7% of visitors. The event mix and buyer share match the full dataset, but small figures (e.g. 267 buyers) carry sampling noise.
- **Bots/outliers:** 11 sampled visitors have ≥ 100 events (maximum 895); they were kept because the source gives no basis for removing them. They do not change user-level funnel counts.
- **Time zone:** timestamps are Unix time (UTC); the shop's local time zone is unknown, so calendar-day retention uses UTC days.
- **Hashed values:** item and visitor IDs are hashed, so no product-level interpretation is possible.
