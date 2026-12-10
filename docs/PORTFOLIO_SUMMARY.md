# Portfolio Summary — Funnel Detective

**One sentence.** A local product-analytics application that reconstructs user journeys from raw event logs, finds where and for whom conversion breaks down, tests whether differences are real, and explains the findings with evidence and stated limitations.

## Competences demonstrated

| Competence | Where it is shown |
|---|---|
| **Product analytics** | Funnel design, conversion windows, four bottleneck definitions, retention cohorts, experiment evaluation at the right funnel stage (`core/funnel_engine.py`, `core/bottlenecks.py`, `core/retention.py`) |
| **Event-based data processing** | Per-user ordered matching on NumPy arrays, deterministic tie-breaking, session vs user units, attribution rules |
| **Data cleaning** | Multi-format loading, encoding/delimiter detection, column mapping, invalid timestamps, two kinds of duplicates, type checks — all reported, nothing invented (`core/validation.py`) |
| **SQL and analytical queries** | DuckDB KPIs and an independent window-function/CTE funnel used to verify the Python engine (`core/sql_queries.py`) |
| **Statistical analysis** | Wilson intervals, pooled z-tests, Fisher's exact test, Holm correction, χ² sample-ratio check, power-based sample size, right-censoring; cross-checked against statsmodels/SciPy |
| **User behaviour analysis** | Segment attribution, new vs returning users, error-event association, cohort decline |
| **Data visualisation** | Interactive Plotly funnel, drop-off, trend (with incomplete periods marked), CI bar charts, heatmaps, retention curves; light and dark themes |
| **Software engineering** | Layered architecture (UI vs core), type hints, 102 automated tests, caching, i18n with parity tests, reproducible scripts, Git history, bugs found through end-to-end testing and fixed |
| **Decision support** | Rule-based insights with evidence, hypotheses, investigation steps, priority and limitations; printable report; safe CSV export |

## What makes it more than a dashboard exercise

- It **proves its central algorithm**: hand-computed expectations, an independent SQL implementation that must agree, and library cross-checks for every statistical formula.
- It **quantifies a methodological error**: naive counting doubled conversion on a controlled dataset (66.7% vs 33.3%).
- It is **honest by construction**: undefined metrics show "—", small segments are never "significant", incomplete periods are excluded, explanations are labelled as hypotheses, and synthetic data is labelled everywhere.
- It was **tested like a product**: the end-to-end browser test pass found real issues (e.g. filters from one dataset silently hiding another, a crash on deep links, a 5-second retention calculation), which were fixed and documented.

## Key numbers (synthetic demo)

- 8,000 users, 44,942 valid events, 91 days; overall conversion 8.8%.
- Highest drop-off: checkout → purchase 68.3%; largest loss: product_view → add_to_cart (3,300 users).
- Mobile checkout completion 21.1% vs desktop 45.4%; recent payment-step decline 36.6% → 26.7% (p < 0.0001).
- 9 of the 10 planted patterns were detected; the tenth (an education experiment effect on a stage not included in the default funnel) is only visible if that stage is added (see the case study).

## Links

- Code entry point: [`app.py`](../app.py) · Core algorithm: [`core/funnel_engine.py`](../core/funnel_engine.py)
- [Case study](ACADEMIC_CASE_STUDY.md) · [Methodology](ANALYTICAL_METHODOLOGY.md) · [Test report](TEST_REPORT.md) · [Interview Q&A](DEFENSE_QUESTIONS.md)
