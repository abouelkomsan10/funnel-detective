# Implementation Plan — Funnel Detective

Status legend: ✅ done and verified · 🔄 in progress · ⏳ planned · ⚠️ simplified (see decision log)

## Phase 1 — Foundation
| Item | Status | Notes |
|---|---|---|
| Environment: Python 3.12 venv, Git | ✅ | Python 3.15 was present but too new for the scientific stack; 3.12 installed with winget. |
| Project structure (`core/`, `components/`, `pages/`, `tests/`, `docs/`) | ✅ | Analytical logic in `core/` has no Streamlit dependency. |
| Synthetic demo data (e-commerce + education, fixed seed) | ✅ | `scripts/generate_demo_data.py`; planted patterns documented in `core/demo_data.py`. |
| File upload (CSV / XLSX / JSON) | ✅ | Delimiter sniffing, UTF-8 / CP1251 / Latin-1, JSON arrays, wrappers and JSON Lines. |
| Column mapping with suggestions | ✅ | Synonym-based suggestions; unmapped optional fields are never invented. |
| Validation and cleaning | ✅ | Missing values, invalid timestamps, exact duplicates, duplicate IDs, revenue type, suspicious dates, multi-group users. |

## Phase 2 — Funnel core
| Item | Status | Notes |
|---|---|---|
| Sequential funnel algorithm (window, ties, repeats) | ✅ | `core/funnel_engine.py`; verified on a hand-checkable dataset and against an independent DuckDB SQL implementation. |
| Funnel builder (templates, add / remove / reorder, window, user vs session) | ✅ | |
| Interactive charts (funnel, drop-off, trend, naive comparison) | ✅ | Plotly. |
| Overview dashboard | ✅ | KPIs computed with DuckDB SQL; nothing hard-coded. |

## Phase 3 — Diagnosis
| Item | Status | Notes |
|---|---|---|
| Bottleneck detection (absolute loss, drop-off rate, slow steps, trend change) | ✅ | Four separate concepts. |
| Segmentation (device, country, source, experiment, new vs returning) | ✅ | Entry-event attribution, Wilson CIs, Holm correction, sample-size flags. |
| Smart insights (rule-based) | ✅ | 10 rules; every insight has evidence, metrics, hypotheses, investigation, priority, limitations. |

## Phase 4 — Retention, experiments, reports
| Item | Status | Notes |
|---|---|---|
| Cohort retention (D1/7/14/30, weekly heatmap, curve, returning trend) | ✅ | Right-censoring handled. |
| A/B testing lab (manual, from data, sample size, SRM) | ✅ | z-test / Fisher, Wilson and Wald CIs; cross-checked with statsmodels. |
| Reports: CSV (formula-injection safe), HTML, printable | ✅ | |
| PDF export | ⚠️ | Via browser "Print → Save as PDF" from the HTML report (see decision D3). |

## Phase 5 — Polish
| Item | Status | Notes |
|---|---|---|
| UI theme (light + dark), logo, empty states | ✅ | |
| Russian translation | ✅ | `locales/ru.json`; a test checks key parity and placeholders. |
| Automated tests | ✅ | See `docs/TEST_REPORT.md`. |
| Browser verification and screenshots | ⏳ | |
| Documentation, case study, portfolio materials | ⏳ | |
| v1.0.0 release tag | ⏳ | Local tag only; nothing is pushed without approval. |

## Decision log
- **D1 — Python 3.12 instead of 3.15.** The pre-installed 3.15 interpreter is newer than the scientific wheels the project depends on; 3.12 is stable and widely supported.
- **D2 — Funnel attempt selection.** Each first-stage occurrence is a possible start; the attempt that reaches the furthest stage wins (earliest start on ties). Without a window this equals greedy matching from the first start, which makes the SQL cross-check exact.
- **D3 — No native PDF generator.** Reliable PDF libraries add heavy dependencies (or system libraries on Windows). The HTML report is print-optimised, so a browser produces the PDF.
- **D4 — Trend detection compares recent vs earlier complete periods.** A first-half / second-half split diluted recent regressions; the most recent third of complete periods is compared with the baseline. Incomplete periods (conversion window not yet elapsed) are excluded.
- **D5 — Demo payment problem starts on day 50.** With day 60 only two *complete* affected weeks remained after excluding incomplete periods, too few for the trend test. The generator was changed (the detector was not).
- **D7 — `app_pages/` instead of `pages/`.** Streamlit auto-discovers a folder named `pages/` and, on a direct deep-link load (e.g. `/funnel`), ran the page script before `app.py` had initialised the session, which crashed. Renaming the folder makes `app.py` + `st.navigation` the only entry point.
- **D6 — Rule-based insights.** Transparent rules instead of a model: explainable, testable and honest about uncertainty.
