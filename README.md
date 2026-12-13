# Funnel Detective

**Find where you lose your users.**

Funnel Detective is a product-analytics tool that reconstructs how users move through a digital product, finds the conversion bottlenecks, and turns the measurements into evidence-based, explainable recommendations. It is built in Python with Streamlit, pandas, DuckDB, SciPy and Plotly. Use it online — no registration, no payment — or run it privately on your own computer.

### 🚀 Live Demo: **[funnel-detective.streamlit.app](https://funnel-detective.streamlit.app)**

Opens with synthetic demo data; you can also upload your own CSV, XLSX or JSON file (max. 50 MB) and download the reports. If the app has been idle, the first visit shows a button to wake it up, and it starts again after a short wait. Please do not upload personal or confidential data to the public demo (see [Security and privacy](#security-and-privacy)).

🇷🇺 [Описание на русском языке](README.ru.md)

![Overview dashboard](docs/screenshots/01_overview.png)

> **Note on data.** The bundled datasets are **synthetic** and generated with a fixed random seed for demonstration. None of the numbers in this repository describe a real business.

---

## Features

| Area | What it does |
|---|---|
| **Data upload** | Drag-and-drop CSV / XLSX / JSON, delimiter and encoding detection, column mapping with suggestions, validation (missing values, invalid timestamps, duplicate events, data types), downloadable sample data and empty template. Files never leave your machine. |
| **Sequential funnel engine** | Real event-order matching with a conversion window, deterministic handling of identical timestamps, protection against repeated events, user- or session-based counting. Cross-checked against an independent DuckDB SQL implementation. |
| **Funnel builder** | E-commerce, SaaS and Education templates or a custom funnel; add, remove and reorder stages; choose the window and the counting unit. |
| **Bottleneck detection** | Four separate concepts: highest drop-off rate, largest absolute loss, unusually slow steps, and statistically tested change over time. |
| **Segmentation** | Device, country, traffic source, experiment group, new vs returning. Wilson confidence intervals, Holm-corrected tests, small-sample flags. |
| **Retention** | Day 1/7/14/30 (exact or rolling), weekly cohort heatmap, retention curve, returning-user trend, with right-censoring handled. |
| **A/B Testing Lab** | Manual input or experiment data; z-test or Fisher's exact test, confidence intervals, sample-size calculator, sample-ratio-mismatch check, plain-language interpretation and caveats. |
| **Smart Insights** | Ten transparent rules (no AI model) that produce evidence, metrics, hypotheses, investigation steps, priority and limitations. |
| **Reports** | Self-contained printable HTML report and CSV exports protected against spreadsheet formula injection. |
| **UI** | Light and dark themes, English and Russian interface. |

## Screenshots

| Funnel analysis | Segmentation |
|---|---|
| ![Funnel](docs/screenshots/03_funnel_analysis.png) | ![Segments](docs/screenshots/04_segmentation.png) |
| **Retention** | **Smart insights** |
| ![Retention](docs/screenshots/05_retention.png) | ![Insights](docs/screenshots/07_insights.png) |
| **Dark theme** | **Russian interface** |
| ![Dark](docs/screenshots/01_overview_dark.png) | ![Russian](docs/screenshots/08_insights_russian_dark.jpg) |

All screenshots are genuine captures of the running application (`scripts/capture_screenshots.py`).

## Quick start (Windows 11)

**Easiest:** double-click **`Start_Funnel_Detective.bat`**. On the first start it creates the Python environment and installs the packages (Python 3.12 must be installed); afterwards it starts the app and opens your browser at http://localhost:8501. Keep its window open while you use the app; close it to stop the server. If the app is already running, it just opens the browser.

Manual setup:

Requirements: **Python 3.12** (tested with 3.12.10). Python 3.15 alpha builds are not supported by the scientific libraries yet.

```powershell
# 1. Install Python 3.12 if needed
winget install --id Python.Python.3.12 -e

# 2. Create a virtual environment and install dependencies
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt

# 3. (Optional) regenerate the synthetic demo data — the CSVs are already included
.\.venv\Scripts\python scripts\generate_demo_data.py

# 4. Launch
.\.venv\Scripts\streamlit run app.py --server.address localhost
```

Then open **http://localhost:8501**. If the virtual environment is activated (`.\.venv\Scripts\Activate.ps1`), the launch command is simply `streamlit run app.py --server.address localhost` (the address option keeps the app private to your computer).

macOS / Linux: use `python3.12 -m venv .venv`, `source .venv/bin/activate`, then the same commands.

## Usage

1. **Pick a data source** in the sidebar: the e-commerce demo, the online-learning demo, or your own upload.
2. **Upload your data** (optional) on *Data Upload*. Required columns: `user_id`, `timestamp`, `event_name`. Map your column names and press *Validate and use this dataset*.
3. **Build the funnel** on *Funnel Analysis*: apply a template or add stages, set the conversion window.
4. Explore **Segmentation**, **Retention** and the **A/B Testing Lab**.
5. Open **Insights & Reports** to read the rule-based findings and download the HTML report or CSV files.

Minimal input file:

```csv
user_id,timestamp,event_name
u1,2026-01-01 10:00:00,visit
u1,2026-01-01 10:01:00,product_view
u1,2026-01-01 10:05:00,purchase
```

The full schema is in [docs/DATA_SCHEMA.md](docs/DATA_SCHEMA.md); an empty template is at [data/templates/event_template.csv](data/templates/event_template.csv).

## Architecture

```mermaid
flowchart LR
    U[CSV / XLSX / JSON] --> L[core.data_loader<br/>read + map columns]
    D[core.demo_data<br/>synthetic generator] --> L
    L --> V[core.validation<br/>clean + report]
    V --> F[core.funnel_engine<br/>sequential matching]
    V --> Q[core.sql_queries<br/>DuckDB KPIs]
    F --> B[core.bottlenecks]
    F --> S[core.segmentation]
    V --> R[core.retention]
    F --> A[core.ab_testing]
    B & S & R & A --> I[core.insights<br/>rule engine]
    I --> P[core.reporting<br/>HTML + safe CSV]
    subgraph UI [Streamlit UI]
      APP[app.py + st.navigation] --> PG[app_pages/*]
      PG --> C[components/*]
    end
    C -. calls .-> F & Q & S & R & A & I & P
```

The analytical core (`core/`) has **no Streamlit dependency**: every calculation is a plain, typed, tested Python function. Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Tech stack

Python 3.12 · Streamlit 1.68 · pandas 3.1 · NumPy 2.5 · DuckDB 2.0 · SciPy 1.18 · statsmodels 0.15 (test cross-checks) · Plotly 7.2 · openpyxl · pytest 9.2

## Testing

```powershell
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest -q
```

**111 tests, all passing** on the recorded run (Windows 11, Python 3.12.10). They cover file loading, validation, the sequential funnel on a hand-verifiable dataset (out-of-order, repeated and same-timestamp events, windows, zero-user funnels), a SQL-vs-Python cross-check, segmentation, retention censoring, A/B statistics cross-checked against statsmodels and SciPy, insights, reports, CSV injection protection, translation completeness, and headless runs of all seven app pages (Streamlit `AppTest`). GitHub Actions runs the suite on Ubuntu with Python 3.12 on every push. See [docs/TEST_REPORT.md](docs/TEST_REPORT.md).

## Results on the synthetic demo (e-commerce, 7-day window)

| Transition | Conversion | Drop-off | Lost |
|---|---|---|---|
| visit → product_view | 85.6% | 14.4% | 1,151 |
| product_view → add_to_cart | 51.8% | 48.2% | **3,300** (largest absolute loss) |
| add_to_cart → checkout | 62.4% | 37.6% | 1,335 |
| checkout → purchase | 31.7% | **68.3%** (highest drop-off) | 1,511 |

Overall conversion 8.8% (700 of 7,997). The tool also detected the planted patterns: weaker mobile checkout (21.1% vs 45.4% on desktop), a significant recent decline of checkout → purchase (36.6% → 26.7%, p < 0.0001), payment-error users converting less, and the experiment's effect on the checkout step. Full results: [docs/results/case_study_results.md](docs/results/case_study_results.md).

## Project structure

```
app.py                  Streamlit entry point (navigation, sidebar)
app_pages/              One file per page (overview, data_upload, funnel, ...)
components/             UI helpers: session state, charts, layout
core/                   Analytical engine (no UI code)
  data_loader.py  validation.py  funnel_engine.py  bottlenecks.py
  segmentation.py  retention.py  ab_testing.py  insights.py
  reporting.py  sql_queries.py  demo_data.py  stats_utils.py  i18n.py
locales/                en.json, ru.json
data/sample/            Synthetic demo datasets + hand-verifiable test set
data/templates/         Empty event template
scripts/                Data generation, case study, screenshot capture
tests/                  pytest suite
docs/                   Documentation, screenshots, generated results
```

## Documentation

- [Project overview](docs/PROJECT_OVERVIEW.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Data schema](docs/DATA_SCHEMA.md)
- [Analytical methodology and formulas](docs/ANALYTICAL_METHODOLOGY.md)
- [Test report](docs/TEST_REPORT.md)
- [Academic case study](docs/ACADEMIC_CASE_STUDY.md)
- [Real-world evaluation (Retailrocket e-commerce data)](docs/REAL_WORLD_EVALUATION.md)
- [Deployment on Streamlit Community Cloud](docs/DEPLOYMENT.md)
- [Portfolio summary](docs/PORTFOLIO_SUMMARY.md) and [portfolio materials](docs/PORTFOLIO_MATERIALS.md)
- [Technical interview questions](docs/DEFENSE_QUESTIONS.md)
- [Implementation plan and decision log](IMPLEMENTATION_PLAN.md) · [Changelog](CHANGELOG.md)

## Security and privacy

- **Online demo (Streamlit Community Cloud):** files you upload are sent over HTTPS to the cloud server that runs the app and processed there in memory. The app does not write them to disk or share them; derived results are cached in server memory for at most one hour. Streamlit Community Cloud is operated by Snowflake under its own terms and privacy policy. **Do not upload personal, confidential or customer-identifying data to the online demo** — use a local installation for such data.
- **Local use:** `Start_Funnel_Detective.bat` (or `--server.address localhost`) makes the app reachable only from your computer; nothing leaves the machine.
- The app itself sends no telemetry (`gatherUsageStats = false`), needs no account and sets no cookies; uploads are limited to 50 MB. On the online demo, the hosting platform (Streamlit Community Cloud) sets its own analytics cookies (e.g. Google Analytics) under Snowflake's privacy policy; a local installation has none of these.
- Event and file names are HTML-escaped; `.xlsx` parsing uses `defusedxml`; CSV exports are protected against spreadsheet formula injection.
- Exports created from demo data are named `SYNTHETIC_demo_*`.

## Known limitations

- Funnels describe *what* users did, not *why*; explanations are hypotheses.
- Data is processed in memory. It was tested with datasets of about 45,000 events (the funnel is computed in under a second); much larger files were not benchmarked, and the tool is not designed for warehouse-scale data.
- A browser refresh starts a new Streamlit session, so an uploaded file must be uploaded again.
- PDF export is done through the browser's *Print → Save as PDF* from the HTML report.
- Segment attributes are taken from the event that started the funnel; other attribution rules are not offered.
- Statistical tests assume independent users; repeated looks at an A/B test are not corrected for.

## License

[MIT](LICENSE)
