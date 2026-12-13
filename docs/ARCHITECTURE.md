# Architecture

## Principles

1. **Analytics separate from presentation.** `core/` contains every calculation and imports nothing from Streamlit. The UI (`app.py`, `app_pages/`, `components/`) only collects settings, calls `core`, caches results and draws them.
2. **One source of truth for numbers.** Pages, the HTML report, the insight engine and `scripts/run_case_study.py` all call the same functions, so reported values match the screen.
3. **Local and private.** Files are read into memory; there is no network call, no telemetry (`gatherUsageStats = false`), and for local use the server only accepts connections from the same computer (`--server.address localhost`, set by the launcher; it is not in `config.toml` so the same code can run on Streamlit Community Cloud). Caches that can hold uploaded data expire after one hour. User-supplied text (event and file names) is HTML-escaped wherever raw HTML is rendered; `.xlsx` files are parsed with `defusedxml` protection; CSV exports are protected against formula injection.
4. **Honest outputs.** Undefined ratios are shown as "—", small samples are flagged, incomplete periods are excluded, hypotheses are labelled as such.

## Component diagram

```mermaid
flowchart TB
    subgraph Presentation
      APP["app.py<br/>page config · st.navigation · sidebar"]
      PAGES["app_pages/<br/>overview · data_upload · funnel · segmentation<br/>retention · ab_testing · insights_reports"]
      COMP["components/<br/>state.py (session, cache, filters)<br/>charts.py (Plotly) · ui.py (layout)"]
    end
    subgraph Core["core/ — no UI dependency"]
      LOAD[data_loader.py] --> VAL[validation.py]
      DEMO[demo_data.py] --> LOAD
      VAL --> FUN[funnel_engine.py]
      VAL --> SQL[sql_queries.py · DuckDB]
      FUN --> BOT[bottlenecks.py]
      FUN --> SEG[segmentation.py]
      VAL --> RET[retention.py]
      FUN --> AB[ab_testing.py]
      STATS[stats_utils.py] --> SEG & AB & BOT
      BOT & SEG & RET & AB --> INS[insights.py]
      INS --> REP[reporting.py]
      I18N[i18n.py + locales/*.json] --> INS & REP
    end
    APP --> PAGES --> COMP --> Core
```

## Data-processing flow

```mermaid
flowchart TD
    A[File or demo dataset] --> B{Format}
    B -->|CSV| C1[decode UTF-8 / CP1251 / Latin-1<br/>comma fast path, else sniff delimiter]
    B -->|XLSX| C2[openpyxl]
    B -->|JSON| C3[array · wrapper · JSON Lines]
    C1 & C2 & C3 --> D[Column mapping<br/>suggested from synonyms, user-confirmed]
    D --> E[Validation & cleaning<br/>missing required · invalid timestamps<br/>exact duplicates · duplicate IDs · types]
    E --> F[Clean events sorted by timestamp, _row]
    F --> G[Sidebar filters: dates · device · source · country]
    G --> H[Sequential funnel per user/session]
    H --> I[Stage & transition tables]
    I --> J[Bottlenecks · Segments · Trend]
    G --> K[Retention cohorts]
    H --> L[A/B groups]
    J & K & L --> M[Rule-based insights]
    M --> N[HTML report · CSV exports]
```

## Module responsibilities

| Module | Responsibility | Key functions |
|---|---|---|
| `core/schema.py` | Column names, synonyms | `REQUIRED_COLUMNS`, `COLUMN_SYNONYMS` |
| `core/data_loader.py` | Read files, map columns | `load_event_file`, `suggest_column_mapping`, `apply_column_mapping` |
| `core/validation.py` | Clean and profile | `validate_and_clean` → `(events, ValidationReport)` |
| `core/funnel_engine.py` | Sequential funnel | `run_funnel`, `compute_entity_progress`, `conversion_trend`, `naive_event_counts` |
| `core/sql_queries.py` | DuckDB SQL | `kpi_summary`, `daily_activity`, `sequential_funnel_sql` |
| `core/bottlenecks.py` | Four bottleneck concepts | `detect_bottlenecks`, `transition_trend` |
| `core/segmentation.py` | Segment comparison | `compare_segments`, `assign_segments` |
| `core/retention.py` | Cohort retention | `retention_table`, `weekly_cohort_matrix` |
| `core/ab_testing.py` | Experiments | `evaluate_ab_test`, `required_sample_size`, `sample_ratio_mismatch` |
| `core/insights.py` | Rule engine | `generate_insights` → `list[Insight]` |
| `core/reporting.py` | Exports | `to_safe_csv`, `build_html_report` |
| `core/i18n.py` | Translations | `t(key, lang, **params)` |

## Streamlit layer

- **Navigation.** `app.py` registers the pages with `st.navigation`. Pages live in `app_pages/` (not `pages/`) so Streamlit's legacy auto-discovery never runs a page without `app.py` initialising the session first.
- **State.** `components/state.py` keeps the active source, uploaded dataset, funnel stages and settings in `st.session_state`. Widget state that must survive page changes uses a "shadow key" pattern (`persistent_widget`), because Streamlit discards state of widgets not rendered on the current page.
- **Dataset-scoped widget keys.** The browser re-sends a widget's last value on every rerun, so filters whose options depend on the data (e.g. the date range) include the dataset key in their widget key. This prevents a demo date range from filtering out an uploaded file.
- **Caching.** Expensive results are cached with `st.cache_data`, keyed by `(dataset key, filter state, funnel configuration)`; DataFrames are passed as unhashed arguments to avoid hashing large tables.

## Why these technologies

| Choice | Reason |
|---|---|
| Streamlit | A complete interactive web UI in Python, launched with one command; no separate frontend/backend. |
| pandas + NumPy | Standard tabular processing; the funnel matcher works on NumPy arrays per user for speed. |
| DuckDB | In-process SQL on DataFrames without a server; used for KPIs and an independent funnel cross-check. |
| SciPy / statsmodels | Well-tested statistical distributions and tests; statsmodels is used in tests to validate our own implementations. |
| Plotly | Interactive charts (hover, zoom) with consistent styling in light and dark modes. |
| JSON locale files | Translations kept outside code; a test enforces that both languages have the same keys and placeholders. |
