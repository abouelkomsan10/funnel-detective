# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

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
- 100 automated tests; scripts for data generation, the case study and screenshot capture.
- Documentation: architecture, data schema, methodology, test report, academic case study, portfolio materials, interview Q&A.

### Fixed during end-to-end testing (before release)
- Deep links crashed because Streamlit auto-ran pages from `pages/` (folder renamed to `app_pages/`).
- Filters of one dataset leaked into another dataset (dataset-scoped widget keys).
- Slow retention curve and slow first CSV load.
- Duration and p-value formatting; template selector state; accessibility and dark-mode contrast.
