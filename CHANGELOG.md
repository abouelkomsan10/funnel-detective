# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- Real-world evaluation on the Retailrocket e-commerce dataset (CC BY-NC-SA 4.0): `scripts/prepare_retailrocket.py`, `scripts/verify_real_world.py`, `docs/REAL_WORLD_EVALUATION.md`. Data files are not committed.
- `Start_Funnel_Detective.bat` double-click launcher.
- Streamlit Community Cloud readiness: runtime/dev requirements split (Linux py3.12 wheels verified), GitHub Actions on Ubuntu, headless tests of all seven pages, `docs/DEPLOYMENT.md`.

### Changed
- `server.address` moved from `config.toml` to the local launch commands so the app can run in the cloud; upload limit 200 → 50 MB; upload-derived caches expire after one hour; privacy notices describe cloud processing.

### Fixed
- Without an `event_id`, events on different products at the same timestamp (e.g. a multi-item order) were wrongly removed as duplicates; product and page are now part of the duplicate key.

## [1.0.0] — 2026-12-10

First complete release.

### Added
- Streamlit application with seven pages: Overview, Data Upload, Funnel Analysis, Segmentation, Retention, A/B Testing Lab, Insights & Reports.
- CSV / XLSX / JSON loading with delimiter and encoding detection, column mapping suggestions and a validation/cleaning report.
- Sequential funnel engine (conversion window, identical-timestamp rule, repeated-event protection, user or session counting) and an independent DuckDB SQL funnel used for verification.
- Bottleneck detection (drop-off rate, absolute loss, slow steps, recent-vs-earlier trend for the funnel and its worst transition).
- Segmentation with entry-event attribution, Wilson intervals, Holm correction and sample-size flags.
- Cohort retention (exact/rolling Day N, weekly cohorts, returning users) with right-censoring.
- A/B testing lab: manual and dataset modes, z-test / Fisher's exact test, confidence intervals, sample-size calculator, sample-ratio-mismatch check.
- Rule-based insight engine (10 rules) with evidence, hypotheses, investigation, priority and limitations.
- Self-contained HTML report and formula-injection-safe CSV exports.
- English and Russian interface; light and dark themes.
- Synthetic e-commerce and online-learning datasets with planted patterns, hand-verifiable test dataset, empty template.
- 111 automated tests; scripts for data generation, the case study and screenshot capture.
- Documentation: architecture, data schema, methodology, test report, academic case study, portfolio materials, interview Q&A.

### Fixed during end-to-end testing (before release)
- Deep links crashed because Streamlit auto-ran pages from `pages/` (folder renamed to `app_pages/`).
- Filters of one dataset leaked into another dataset (dataset-scoped widget keys).
- Slow retention curve and slow first CSV load.
- Duration and p-value formatting; template selector state; accessibility and dark-mode contrast.

### Security and correctness fixes from the release audit (before release)
- The app now listens on `localhost` only (Streamlit's default exposed it to the local network).
- Event names and file names are HTML-escaped wherever they are rendered as raw HTML.
- `.xlsx` uploads are parsed with `defusedxml` protection against malicious XML.
- A generated HTML report is withdrawn when the dataset, filters, funnel, options or language change, so a download always matches the screen.
- "Invalid timestamp" and "missing required value" are now mutually exclusive, so removal counts add up.
- "Sessions" counting is disabled when the dataset has no usable `session_id`.
- Exports created from demo data are named `SYNTHETIC_demo_*`; `data/sample/README.md` labels the sample files.
- Phone layout: the sidebar starts collapsed and funnel-stage rows stay on one line.
- `scripts/run_case_study.py` no longer crashes when its output is redirected on Windows.
