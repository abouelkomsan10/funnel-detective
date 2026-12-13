# Test Report

Recorded run: **2026-12-10**, Windows 11 Home (10.0.26300), Python 3.12.10, pytest 9.2.0.
Command: `.\.venv\Scripts\python -m pytest -v`
Full log: [results/pytest_output.txt](results/pytest_output.txt) (local paths redacted).

## Summary

| Result | Count |
|---|---|
| Passed | **111** |
| Failed | 0 |
| Skipped / errors | 0 |

| Test file | Tests | Covers |
|---|---|---|
| `test_funnel_engine.py` | 20 | sequential matching, out-of-order events, repeated events, identical timestamps, conversion windows (incl. inclusive boundary), later-start recovery, zero-user funnels, conversion & drop-off maths, median times, session mode, invalid configs, naive vs sequential, SQL cross-check (hand + demo data), trend completeness |
| `test_data_loading.py` | 18 | CSV (comma, semicolon, CP1251), JSON (array, wrapper, JSON Lines), XLSX round-trip, unsupported/empty files, mapping suggestions, required columns, invalid timestamps, missing values, duplicates with/without `event_id`, ID/revenue types, epoch & time-zone parsing, tie-break ordering, multi-group users, demo data-quality issues, removal counts add up, multi-item purchases are not duplicates |
| `test_segmentation_bottlenecks.py` | 10 | segment counts, entry-event attribution, new vs returning, totals add up, sample flags, Holm correction, Wilson/z-test edge cases, distinct bottleneck concepts, planted demo bottlenecks and trend |
| `test_retention.py` | 6 | exact and rolling Day-N with censoring, activity-event filter, weekly matrix with unobservable cells, returning-user trend, empty inputs |
| `test_ab_testing.py` | 14 | z-test vs statsmodels, Wilson CIs vs statsmodels, difference CI, Fisher's exact vs SciPy, degenerate rates, input validation (4 cases), α validation, sample size (textbook value 3,841), SRM, experiment from funnel, planted demo effect |
| `test_insights_reporting.py` | 28 | planted-pattern detection, required insight fields, numbers in evidence match calculations, priority ordering, small-sample rule, Russian insights, topic mapping, duration formatting (8 cases), CSV formula injection (8 cases), CSV round-trip, HTML report values, HTML escaping, Russian report |
| `test_app_pages.py` | 8 | all seven pages run headlessly (Streamlit `AppTest`) without exceptions and show their title; A/B result saved via "Use this result in the report" and included in the generated HTML report |
| `test_locales_demo.py` | 7 | every translation key used in code exists, EN/RU key and placeholder parity, dynamic key families, demo determinism and size requirements, education events, synthetic labels on demo exports |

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

## Online deployment check (2026-12-13)

Public URL: **https://funnel-detective.streamlit.app** (Streamlit Community Cloud, Python 3.12). Linux CI on GitHub Actions (Ubuntu, Python 3.12): **111 passed**.

| Check | Method | Result |
|---|---|---|
| Public access without signing in | `curl` with a fresh cookie jar | HTTP 200 on the app URL after the platform's automatic redirects; no login page |
| Incognito visit of all seven pages by direct link | headless Chrome, `--incognito`, new empty profile | all seven pages render their own title; 0 exceptions; charts present; no login or sleep screen |
| Pages via the sidebar (signed-out browser) | built-in browser, never signed in to Streamlit | 7/7 pages, 0 exceptions, about 6 s per page |
| Demo figures online | Overview page | 8,000 users · 44,942 events · 1,134 active · 50.0% returning · 700 conversions · 8.8% — identical to the local run |
| Upload | hand-verifiable CSV uploaded through the page | 40/40 rows valid, 10 users; funnel 9 → 7 → 4 → 3 → 3, 33.3%, median 6m 00s — identical to the hand calculation |
| Downloads | files fetched from the live server | HTML report, 7 CSV files and insights JSON: HTTP 200, correct names and row counts; report numbers match the screen, no scripts, cloud-accurate privacy footer |

Observation: the hosting platform sets its own analytics cookies (Google Analytics `_ga`/`_gid`, Segment `ajs_anonymous_id`); the README privacy section was corrected to say so.

## Release audit (2026-12-10)

An end-of-project audit re-reviewed the code, recomputed results independently and repeated the browser checks.

### Independent recalculation — 23 of 23 checks passed

A separate script (not part of the app) recomputed results in a different way:

| Check | Method | Result |
|---|---|---|
| Funnel stage counts with 7-day, no and 1-hour windows (e-commerce demo) | exhaustive search over ordered event combinations per user; validated against a pure `itertools.combinations` brute force on 1,500 users | identical: `[7997, 6846, 3546, 2211, 700]`, `[…, 704]`, `[…, 667]` |
| Conversion, drop-off, lost, median time to convert, stage-time ordering, window respected | direct pandas formulas | identical |
| KPIs (users, events, active users, returning users) | plain pandas | identical to DuckDB SQL |
| Segment z-tests, Holm correction, Wilson CIs | `statsmodels` `proportions_ztest`, `multipletests(method="holm")`, `proportion_confint` | identical |
| Transition trend p-value | `statsmodels` | identical (3.36 × 10⁻⁶) |
| A/B difference CI, Fisher's exact test | `statsmodels` `confint_proportions_2indep`, `scipy.stats.fisher_exact` | identical |
| Sample-size formula | power evaluated at the returned *n* | 80.00% |
| Day 1/7/14/30 retention | brute-force Python sets per user | identical |

### Browser checks (built-in browser, localhost)

| Check | Result |
|---|---|
| XLSX upload (hand-verifiable dataset as .xlsx) | ✅ 40/40 rows valid; funnel 9 → 7 → 4 → 3 → 3, 33.3%, median 6m 00s — identical to the hand calculation (row order, and therefore the tie rule, preserved) |
| JSON upload with hostile event names (`=HYPERLINK(...)`, `<img src=x onerror=alert(1)>`) | ✅ loaded; names shown as plain text; no element injected; no script executed |
| CSV downloads (8 exports) fetched from the server | ✅ HTTP 200, correct file names, content matches the screen; formula cell exported as `'=HYPERLINK(...)`; 0 unprotected formula cells |
| HTML report download | ✅ attachment, `text/html`; hostile tag escaped; no `<script>`; numbers match; uploaded data not labelled synthetic |
| Stale report | ✅ after changing a report option the old download is withdrawn with an explanation |
| Phone layout (375 × 812) | ✅ content stacks; sidebar starts collapsed; funnel-stage rows stay on one line (fixed during audit); wide tables scroll horizontally |
| Tablet (768 × 1024) and desktop (1440 × 900) | ✅ two-column layout; desktop unchanged by the phone CSS |
| All 7 pages after the fixes | ✅ 0 Python exceptions; charts rendered |
| Server binding | ✅ only `http://localhost:8501` (no network URL) |

Browser console: the only errors were (a) connection-refused messages while the server was restarted and (b) Streamlit's own deep-link probe `/<page>/_stcore/health` → 404, followed by a successful `/_stcore/health` → 200. Neither comes from the application.

### Issues found and fixed during the audit

| Issue | Severity | Fix |
|---|---|---|
| Server reachable from the local network (Streamlit default) | high (privacy) | `server.address = "localhost"` |
| Event/file names inserted unescaped into raw-HTML components | medium (HTML injection from crafted data) | `html.escape` in bottleneck boxes, insight badges, sidebar |
| `.xlsx` parsed without XML-attack protection | low–medium | added `defusedxml` (openpyxl uses it automatically) |
| Downloaded HTML report could be outdated after changing settings | medium (wrong numbers) | report tied to a settings signature |
| Row missing `user_id` *and* with a bad timestamp counted twice | low (reporting) | mutually exclusive reasons; new test |
| "Sessions" selectable without usable `session_id` | low | option disabled |
| Demo exports and sample files not labelled synthetic outside the app | medium (labelling) | `SYNTHETIC_demo_*` file names; `data/sample/README.md` |
| Phone: sidebar covered the page; stage editor very long | low (usability) | `initial_sidebar_state="auto"`; one-line stage rows |
| Case-study script crashed on non-UTF-8 consoles | low | UTF-8 stdout |

## Not executed / limitations of testing

- Files were not actually saved by clicking *Download* in a real browser profile; the served bytes were fetched and inspected instead (same content).
- Printing the HTML report to PDF was not tested automatically.
- Phone and tablet layouts were checked with viewport emulation in a Chromium-based browser, not on physical devices; other browsers (Firefox, Safari) and macOS/Linux were not tested.
- No load/performance test beyond the ~45k-event demo datasets.
- No automated UI test suite (e.g. Playwright); UI checks were manual/scripted as listed above.
