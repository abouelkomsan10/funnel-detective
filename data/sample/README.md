# Sample data — SYNTHETIC

**Every file in this folder is synthetic demonstration data.** The users, countries (`Northland`, `Southmere`, `Eastvale`, `Westoria`, `Centralia`), products and events are fictional. Nothing here describes a real business, and the numbers must not be presented as real results.

| File | Contents | How it was made |
|---|---|---|
| `demo_ecommerce.csv` | 8,000 fictional users, 44,997 raw rows (2026-07-01 – 2026-09-29) | `python scripts/generate_demo_data.py` (fixed random seed 42); patterns planted on purpose, see `core/demo_data.py` |
| `demo_education.csv` | 8,500 fictional users, 32,267 raw rows (online learning) | same script (seed 43) |
| `hand_verifiable_funnel.csv` | 10 users, 40 events with hand-computed expected results | written by hand for testing; see `docs/TEST_REPORT.md` |

The demo files deliberately contain a few defects (duplicate rows, invalid timestamps, missing device values) to demonstrate the validation step.

Files exported from the application while a demo dataset is active are named `SYNTHETIC_demo_*`.
