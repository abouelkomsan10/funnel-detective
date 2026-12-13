# Portfolio Materials

Drafts for publication. **Nothing here has been published.** Review and edit before posting; all numbers come from synthetic demonstration data and must be described that way.

---

## 1. GitHub repository description (≤ 350 characters)

> Funnel Detective — find where you lose your users. Local product-analytics tool (Python, Streamlit, DuckDB, SciPy) with a sequential funnel engine, bottleneck detection, segmentation with corrected statistics, cohort retention, an A/B testing lab and explainable rule-based insights. 111 tests. EN/RU.

**Website field:** leave empty (local app) or link to a demo video.

## 2. GitHub topics

`product-analytics` `funnel-analysis` `conversion-rate` `data-analysis` `streamlit` `python` `pandas` `duckdb` `sql` `ab-testing` `statistics` `cohort-analysis` `retention` `data-visualization` `plotly` `user-behavior` `portfolio-project`

## 3. LinkedIn announcement — English

> I built **Funnel Detective**, a local product-analytics tool that answers one question: *where do we lose our users?*
>
> Instead of dividing event counts, it reconstructs each user's journey in order and within a time window. On a small controlled dataset I built to test this, naive counting reported 66.7% conversion while the correct sequential value was 33.3% — exactly the kind of error that sends teams to fix the wrong step.
>
> What it does:
> 🔹 Sequential funnels with conversion windows (verified against an independent SQL implementation)
> 🔹 Bottlenecks reported as four different concepts — rate, absolute loss, timing, change over time
> 🔹 Segment comparison with confidence intervals and multiple-testing correction
> 🔹 Cohort retention that doesn't count new users as churned
> 🔹 An A/B testing lab with sample-size planning and sample-ratio checks
> 🔹 Rule-based insights that separate evidence from hypotheses
>
> Built with Python, Streamlit, pandas, DuckDB, SciPy and Plotly; 111 automated tests; English and Russian interface. The demo uses synthetic data with planted patterns, so every finding can be checked against ground truth.
>
> This project is part of my master's admission portfolio. Code and documentation: [GitHub link]
>
> #ProductAnalytics #DataAnalysis #Python #SQL #ABTesting #Statistics #Streamlit

## 4. LinkedIn announcement — Russian

> Я разработал **Funnel Detective** — локальный инструмент продуктовой аналитики, который отвечает на вопрос: *где мы теряем пользователей?*
>
> Вместо деления количества событий он восстанавливает путь каждого пользователя по порядку и в пределах окна времени. На небольшом контрольном наборе данных, созданном для проверки, наивный подсчёт показал конверсию 66,7%, а корректная последовательная — 33,3%. Именно такая ошибка заставляет команды исправлять не тот шаг.
>
> Возможности:
> 🔹 Последовательные воронки с окном конверсии (результат сверяется с независимой SQL-реализацией)
> 🔹 Узкие места как четыре разных понятия: доля оттока, абсолютная потеря, время, изменение во времени
> 🔹 Сравнение сегментов с доверительными интервалами и поправкой на множественные сравнения
> 🔹 Когортное удержание без учёта новых пользователей как ушедших
> 🔹 Лаборатория A/B-тестов с расчётом размера выборки и проверкой пропорций групп
> 🔹 Инсайты на основе правил, отделяющие данные от гипотез
>
> Стек: Python, Streamlit, pandas, DuckDB, SciPy, Plotly; 111 автоматических тестов; интерфейс на русском и английском. В демо используются синтетические данные с заложенными закономерностями, поэтому каждый вывод можно сверить с эталоном.
>
> Проект входит в моё портфолио для поступления в магистратуру. Код и документация: [ссылка на GitHub]
>
> #продуктоваяаналитика #анализданных #Python #SQL #ABтестирование #статистика

## 5. CV project description

**Funnel Detective — product analytics tool** · Python, Streamlit, pandas, DuckDB/SQL, SciPy, Plotly · 2026
- Built a sequential event-based funnel engine with conversion windows and deterministic tie-handling, verified against an independent DuckDB SQL implementation and a hand-computed test set.
- Implemented bottleneck detection, segment comparison (Wilson CIs, Holm correction), right-censored cohort retention and an A/B testing lab (z-test/Fisher, sample size, SRM).
- Designed an explainable rule-based insight engine and safe HTML/CSV reporting; 111 automated tests; English/Russian UI.
- Showed on controlled data that naive event counting doubled the measured conversion rate (66.7% vs 33.3%).

## 6. University admission portfolio description

### English

Funnel Detective is a software tool I designed and implemented to study how digital products lose users between important steps. It loads raw event logs, cleans and validates them, and reconstructs each user's journey with a sequential funnel algorithm that respects event order and a conversion window. On top of this engine it detects bottlenecks under four explicitly different definitions, compares user segments with confidence intervals and multiple-testing correction, measures cohort retention while handling right-censoring, and evaluates A/B experiments with appropriate tests and sample-size planning. A rule-based insight engine turns the results into recommendations that separate measured evidence from hypotheses.

The project combines software engineering (a layered architecture with 111 automated tests, an independent SQL implementation used to verify the main algorithm) with statistics and product analytics. In an accompanying case study on synthetic data with known, planted patterns, I show that naive event counting can double a measured conversion rate, that rate-based and count-based bottlenecks point to different steps, and that experiments must be evaluated at the funnel stage they actually change. The project reflects my interest in data-driven product decisions and in methods that remain honest about uncertainty.

### Русский

Funnel Detective — программный инструмент, который я спроектировал и реализовал, чтобы исследовать, как цифровые продукты теряют пользователей между ключевыми шагами. Он загружает журналы событий, очищает и проверяет их и восстанавливает путь каждого пользователя с помощью алгоритма последовательной воронки, учитывающего порядок событий и окно конверсии. На основе этого ядра инструмент находит узкие места по четырём явно разным определениям, сравнивает сегменты пользователей с доверительными интервалами и поправкой на множественные сравнения, измеряет когортное удержание с учётом цензурирования и оценивает A/B-эксперименты подходящими тестами с расчётом размера выборки. Механизм инсайтов на основе правил превращает результаты в рекомендации, отделяя измеренные данные от гипотез.

Проект объединяет программную инженерию (многоуровневая архитектура, 111 автоматических тестов, независимая SQL-реализация для проверки основного алгоритма) со статистикой и продуктовой аналитикой. В сопровождающем исследовании на синтетических данных с заранее заложенными закономерностями я показываю, что наивный подсчёт событий может вдвое завысить конверсию, что узкие места по доле и по количеству потерь указывают на разные шаги и что эксперименты нужно оценивать на том этапе воронки, который они действительно меняют. Проект отражает мой интерес к принятию продуктовых решений на основе данных и к методам, честно учитывающим неопределённость.

## 7. Two-minute demonstration video script

| Time | Screen | Narration |
|---|---|---|
| 0:00–0:12 | Overview page | "This is Funnel Detective, a local tool that finds where a digital product loses its users. Everything runs on my computer; the demo data is synthetic, with patterns I planted so we can check the answers." |
| 0:12–0:30 | Overview KPIs, funnel snapshot | "Eight thousand users, about forty-five thousand events. Overall, 8.8% of visitors purchase within seven days, and the dashboard already points to checkout to purchase as the biggest bottleneck." |
| 0:30–0:50 | Funnel page: builder, then chart and bottleneck panel | "Funnels are built from any events. The engine matches them in order and within a window, so a purchase before a visit doesn't count. Notice two different bottlenecks: the worst rate is checkout to purchase, but the most users are lost at add-to-cart." |
| 0:50–1:02 | Naive vs sequential tab | "Naive counting would say 10.1%. On a controlled dataset it doubled the true conversion rate." |
| 1:02–1:20 | Segmentation page | "Segmenting by device shows the problem is mobile: checkout completion is 21% on mobile versus 45% on desktop. Tests are corrected for multiple comparisons, and tiny segments are flagged instead of over-interpreted." |
| 1:20–1:32 | Funnel trend / bottleneck panel | "The payment step also got significantly worse in recent weeks — 37% to 27%." |
| 1:32–1:45 | A/B lab, from dataset, target = checkout | "Variant B has no significant effect on purchases — but at the checkout step it does. The sample-size calculator explains why: the overall test was underpowered." |
| 1:45–1:55 | Insights page, expand an insight | "Insights are rule-based: each shows the evidence, hypotheses to check, suggested investigation and its limitations." |
| 1:55–2:00 | Download HTML report, language switch | "Results export to a printable report, in English or Russian. Thanks for watching." |
