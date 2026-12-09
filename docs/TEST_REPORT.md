# Test Report

Recorded run: **2026-12-10**, Windows 11 Home (10.0.26300), Python 3.12.10, pytest 9.2.0.
Command: `.\.venv\Scripts\python -m pytest -v`
Full log: [results/pytest_output.txt](results/pytest_output.txt) (local paths redacted).

## Summary

| Result | Count |
|---|---|
| Passed | **100** |
| Failed | 0 |
| Skipped / errors | 0 |

| Test file | Tests | Covers |
|---|---|---|
| `test_funnel_engine.py` | 20 | sequential matching, out-of-order events, repeated events, identical timestamps, conversion windows (incl. inclusive boundary), later-start recovery, zero-user funnels, conversion & drop-off maths, median times, session mode, invalid configs, naive vs sequential, SQL cross-check (hand + demo data), trend completeness |
| `test_data_loading.py` | 16 | CSV (comma, semicolon, CP1251), JSON (array, wrapper, JSON Lines), XLSX round-trip, unsupported/empty files, mapping suggestions, required columns, invalid timestamps, missing values, duplicates with/without `event_id`, ID/revenue types, epoch & time-zone parsing, tie-break ordering, multi-group users, demo data-quality issues |
| `test_segmentation_bottlenecks.py` | 10 | segment counts, entry-event attribution, new vs returning, totals add up, sample flags, Holm correction, Wilson/z-test edge cases, distinct bottleneck concepts, planted demo bottlenecks and trend |
| `test_retention.py` | 6 | exact and rolling Day-N with censoring, activity-event filter, weekly matrix with unobservable cells, returning-user trend, empty inputs |
| `test_ab_testing.py` | 14 | z-test vs statsmodels, Wilson CIs vs statsmodels, difference CI, Fisher's exact vs SciPy, degenerate rates, input validation (4 cases), α validation, sample size (textbook value 3,841), SRM, experiment from funnel, planted demo effect |
| `test_insights_reporting.py` | 28 | planted-pattern detection, required insight fields, numbers in evidence match calculations, priority ordering, small-sample rule, Russian insights, topic mapping, duration formatting (8 cases), CSV formula injection (8 cases), CSV round-trip, HTML report values, HTML escaping, Russian report |
| `test_locales_demo.py` | 6 | every translation key used in code exists, EN/RU key and placeholder parity, dynamic key families, demo determinism and size requirements, education events |

## Hand-verifiable dataset

`data/sample/hand_verifiable_funnel.csv` — 10 users, 40 events, funnel `visit → product_view → add_to_cart → checkout → purchase`. Expected results were derived by hand before running the code.

| User | Events (in file order) | What it tests | Expected stage reached |
|---|---|---|---|
| u1 | all five stages in order | happy path | 5 |
| u2 | visit, product_view | early exit | 2 |
| u3 | purchase, checkout, add_to_cart, product_view, visit | fully reversed order | 1 |
| u4 | visit, add_to_cart, product_view, checkout, purchase | cart before view | 2 |
| u5 | four stages, purchase 3 days later | conversion window | 5 (no window) / 4 (1-day window) |
| u6 | visit ×3, product_view ×2, add_to_cart | repeated events | 3 |
| u7 | purchase only | never entered | not counted |
| u8 | duplicate checkout and purchase | duplicates | 5 |
| u9 | visit and product_view at the same second, visit first in file | tie rule | 2 |
| u10 | product_view and visit at the same second, product_view first | tie rule | 1 |

| Stage | Expected users (no window) | Expected (1-day window) | Naive users with event |
|---|---|---|---|
| visit | 9 | 9 | 9 |
| product_view | 7 | 7 | 9 |
| add_to_cart | 4 | 4 | 6 |
| checkout | 3 | 3 | 5 |
| purchase | 3 | 2 | 6 |

All expectations are asserted in `test_funnel_engine.py` and pass. Median visit → product_view time is 120 s (durations 0, 60, 60, 120, 120, 120, 300 s); median time to convert is 360 s (300 s, 360 s, 3 days).

## Cross-validation

- **Python vs SQL funnel**: `sequential_funnel_sql` (DuckDB) returns `[9, 7, 4, 3, 3]` on the hand dataset and `[7997, 6846, 3546, 2211, 704]` on the e-commerce demo, identical to the Python engine without a window.
- **Statistics**: z-test, Wilson intervals and Fisher's exact test agree with statsmodels / SciPy to floating-point tolerance; the sample-size formula reproduces the textbook 3,841 users per group (10% → 12%, α = 0.05, power 0.8).

## Manual end-to-end testing in the browser

Performed on 2026-12-10 in the Claude desktop app's built-in browser against `streamlit run app.py` (http://localhost:8501), at a 1440×900 viewport.

| Workflow | Result |
|---|---|
| Overview loads with demo data; KPIs match `scripts/run_case_study.py` (8,000 users, 44,942 events, 1,134 active, 50.0% returning, 700 conversions, 8.8%) | ✅ |
| Funnel page: move stage 1 down → metrics recalculated for the new order; apply template restores | ✅ |
| Funnel tabs: conversion table, naive vs sequential (10.1% naive vs 8.8% sequential) | ✅ |
| Bottleneck panel shows four concepts incl. significant checkout → purchase decline | ✅ |
| Segmentation: mobile flagged significantly worse (5.9% vs 12.4%), `(missing)` n=4 flagged insufficient | ✅ |
| Retention: Day-N cards, cohort heatmap with unobservable cells empty, curve, returning trend | ✅ |
| A/B lab manual: 400/5000 vs 460/5000 → p = 0.0323; conversions > users → validation error | ✅ |
| A/B lab from dataset: A 8.65% vs B 8.86%, p = 0.7385, SRM check | ✅ |
| Insights list and HTML report generation + in-app preview (numbers match dashboard) | ✅ |
| Upload of a semicolon CSV with non-standard column names; required-field error; manual mapping; invalid timestamp removed; SaaS template auto-selected; funnel 4 → 2 → 1 → 1 (25%) matches hand calculation | ✅ |
| Language switch to Russian (navigation, insights, evidence text) | ✅ |
| Sidebar Device filter = mobile → funnel recalculated (4,511 entrants, 5.7%); *Reset filters* restores 7,997 | ✅ |
| Switching to an uploaded dataset resets the date filter to that dataset's range (2026-02-01 – 02-03) | ✅ |
| Dark theme | ✅ |

### Bugs found during browser testing and fixed

| Bug | Fix |
|---|---|
| Deep link (e.g. `/funnel`) in a new session crashed: Streamlit auto-ran `pages/*.py` before `app.py` | Renamed folder to `app_pages/` |
| Demo date-range filter persisted after switching to an uploaded dataset (browser re-sends widget values) | Dataset-scoped widget keys; reset via key generation |
| Retention page took ~5 s (31 separate groupbys) | Vectorised `retention_table` (0.04 s) |
| First load slow because CSV delimiter sniffing used the Python parser | Fast C-parser path first |
| "15m 60s" duration rounding; "p = < 0.0001" wording | Integer-based formatter; `fmt_p` helper |
| Template selector showed E-commerce while SaaS funnel was applied | Selector defaults to the matching template |
| Icon-only stage buttons had no accessible name; low-contrast badges in dark mode | Text glyph buttons; solid badges |

## Not executed / limitations of testing

- Clicking the browser **Download** buttons was not exercised (to avoid writing files into the user's Downloads folder); the downloaded content is produced by `to_safe_csv` / `build_html_report`, which are unit-tested, and the HTML report was checked in the in-app preview and saved to `docs/results/sample_report.html` by script.
- **XLSX and JSON uploads** were tested at the loader level (unit tests), not through the browser upload widget.
- **Printing to PDF** from the HTML report was not tested automatically.
- Mobile/tablet viewports, browsers other than Edge/Chromium, and macOS/Linux were not tested.
- No load/performance test beyond the ~45k-event demo datasets.
- No automated UI tests (e.g. Playwright); UI was verified manually as listed above.
