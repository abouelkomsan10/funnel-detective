# Analytical Methodology

This document explains every calculation in Funnel Detective at the level of a software-engineering student. Code references point to `core/`.

---

## 1. Sequential funnel (`funnel_engine.py`)

### 1.1 Definitions

- A **funnel** is an ordered list of stages `S1 … Sk` (event names), `k ≥ 2`.
- An **entity** is what we count: a **user** (default) or a **session** (all stages must happen in the same `session_id`).
- A **conversion window** `W` (optional) limits how long after the first stage the later stages may happen.

### 1.2 Algorithm

For each entity:

1. Keep only events whose name is a funnel stage and sort them by `(timestamp, _row)`.
   `_row` is the event's position in the original file, so **events with identical timestamps keep their file order**. This makes the result deterministic and documents an otherwise ambiguous situation.
2. Every occurrence of `S1` is a possible **start**. For one start:
   - walk forward through the sorted events;
   - when the next event's name equals the next required stage, *match* it (record its time) and move to the following stage;
   - stop when all stages are matched, the events run out, or (with a window) an event is later than `start + W`.
   An event can satisfy at most one stage, and a stage must come **strictly after** the previously matched event in the sorted order.
3. Among all starts, keep the attempt that reached the **furthest stage**; ties go to the **earliest start**.

Each entity therefore contributes **at most once per stage**: repeated `visit` or `purchase` events cannot inflate counts.

```text
events of user u6 (sorted):  visit  visit  product_view  visit  product_view  add_to_cart
funnel:                      visit → product_view → add_to_cart → checkout
start at 1st visit:          ✔visit ·      ✔product_view ·      ·            ✔add_to_cart   → reached 3
```

Complexity: `O(Σ starts_u × events_u)` per user, which is linear in practice (users rarely have many starts). The 45k-event demo is processed in well under a second.

**Why "furthest attempt"?** With a window, a user may fail on the first visit but convert on a later one. Starting only from the first visit would wrongly mark them as lost. Without a window, the earliest start always reaches the furthest stage (greedy subsequence matching is optimal), so the result equals the simpler "first start" rule. This equivalence is used to cross-check the engine against an independent SQL implementation (`sql_queries.sequential_funnel_sql`, see §8).

### 1.3 Metrics

Let `n_i` = number of entities that reached stage `i` (`n_1` = entered).

| Metric | Formula |
|---|---|
| Conversion from previous (stage *i*) | `n_i / n_{i-1}` |
| Conversion from start | `n_i / n_1` |
| Overall conversion | `n_k / n_1` |
| Drop-off rate (transition *i−1 → i*) | `1 − n_i / n_{i-1}` |
| Lost entities | `n_{i-1} − n_i` |
| Median time between stages | median of `t_i − t_{i-1}` over entities that reached *i* |
| Median time to convert | median of `t_k − t_1` over converters |

**Zero denominators.** If `n_{i-1} = 0` the ratio is *undefined*: it is stored as `NaN` and displayed as "—", never as 0%.

### 1.4 Conversion trend and incomplete periods

Entities are grouped by the day/week they entered (`t_1`). A period is **incomplete** if `period_end + W > last event in the data` (7 days when no window is set): users who entered late have not had the full window to convert, so their rate is biased downwards. Incomplete periods are shown as hollow grey points and excluded from trend tests.

### 1.5 Naive counting (for comparison)

`naive_event_counts` counts, per stage, the users who did that event **at any time, in any order, without a window**. The case study (§ Experiment 1) shows how this overstates conversion.

---

## 2. Bottleneck detection (`bottlenecks.py`)

These are **four different concepts**, reported separately:

| Concept | Definition |
|---|---|
| Highest drop-off rate | transition with max `1 − n_i/n_{i-1}` |
| Largest absolute loss | transition with max `n_{i-1} − n_i` |
| Slow transition | median duration ≥ 2 × the median of all transition medians (needs ≥ 2 transitions) |
| Change over time | recent vs earlier complete periods, two-proportion z-test (whole funnel and the highest-drop-off transition) |

Ties are resolved by taking the earliest transition. **Recent vs earlier:** with `m` complete periods, the last `max(2, ⌊m/3⌋)` are compared with all earlier ones (requires `m ≥ 4`). A first-half/second-half split was tried first and diluted recent regressions (decision D4 in `IMPLEMENTATION_PLAN.md`).

---

## 3. Segmentation (`segmentation.py`)

### 3.1 Attribution rule

An entity's segment is the attribute value recorded on **the event that started its funnel attempt**. If that value is empty, the entity belongs to `(missing)`. This keeps segments mutually exclusive when users switch device or source. *New vs returning*: returning if the user was active on an earlier calendar day than the funnel start.

### 3.2 Statistics

For segment *s* with `x_s` conversions out of `n_s` entities, compared with all other entities (`x_r`, `n_r`):

- **Wilson score interval** (95% by default):
  `p̂ = x/n`, `centre = (p̂ + z²/2n) / (1 + z²/n)`, `half = z·√(p̂(1−p̂)/n + z²/4n²) / (1 + z²/n)`.
- **Two-proportion z-test (pooled)**:
  `p = (x_s + x_r)/(n_s + n_r)`, `SE = √(p(1−p)(1/n_s + 1/n_r))`, `z = (x_s/n_s − x_r/n_r)/SE`, two-sided `p-value = 2·(1 − Φ(|z|))`.
- **Holm–Bonferroni correction** across all segments of the dimension: sort p-values ascending, `p_(j)·(m − j + 1)`, enforce monotonicity, cap at 1.
- **Sample flags**: `< 30` → *insufficient* (no test), `< min_sample` (default 100) → *small*; only *ok* segments can be significant.

**Filters vs segments.** The sidebar filters are *event-level*: filtering Device = mobile keeps only mobile events, so a user who switches device can still enter the funnel on a mobile visit. Segmentation is *user-level* (entry-event attribution). Counts can therefore differ slightly: on the demo, filtering to mobile gives 4,511 entrants, while the mobile segment contains 4,438.

A segment is reported as *under-performing* when it is significant after correction, below the rest, and at least 15% lower in relative terms.

---

## 4. Retention (`retention.py`)

- **Activity** = selected events (default: any event).
- **Cohort day** `c_u` = first activity day of user *u*. **Day offset** = calendar days since `c_u`.
- **Eligibility (right-censoring)**: user *u* counts for day *N* only if `c_u + N ≤ last observed day`.
- **Exact Day-N retention** = |{eligible users active on day N}| / |eligible users|.
- **Rolling Day-N retention** = |{eligible users active on day N or later}| / |eligible users|.
- **Weekly cohorts**: users grouped by the Monday of `c_u`'s week. Week *k* covers offsets `7k … 7k+6`; a user is eligible for week *k* only if that whole week is observed (week 0 is always observable). Unobservable cells are empty, **not 0%**.
- **Returning users per week**: active that week and first seen in an earlier week.

The implementation is vectorised: per-user cohort day and maximum offset are computed once, then each N is a cheap mask (31 retention points in ~0.04 s on the demo).

---

## 5. A/B testing (`ab_testing.py`)

Inputs: control `n_A, x_A`, variant `n_B, x_B`, significance level `α`.

| Quantity | Formula |
|---|---|
| Rates | `p_A = x_A/n_A`, `p_B = x_B/n_B` |
| Absolute difference | `Δ = p_B − p_A` |
| Relative change | `Δ / p_A` (undefined if `p_A = 0`) |
| CI of each rate | Wilson interval |
| CI of the difference | `Δ ± z_{1−α/2} · √(p_A(1−p_A)/n_A + p_B(1−p_B)/n_B)` (unpooled Wald) |
| Test | pooled two-proportion z-test; **Fisher's exact test** if any expected cell count `< 5` (or if forced) |
| Sample size per group | `n = (z_{1−α/2}·√(2p̄(1−p̄)) + z_{1−β}·√(p₁(1−p₁)+p₂(1−p₂)))² / (p₂−p₁)²`, `p̄ = (p₁+p₂)/2` |
| Sample-ratio mismatch | χ² goodness-of-fit of `(n_A, n_B)` against the expected split (default 50/50) |

Validation rejects negative or non-integer counts, empty groups, conversions above group size and `α ∉ (0, 0.5)`.

**From data**: eligible = entities that entered stage 1; conversion = reaching a chosen stage; the group comes from the user's `experiment_group`; users seen in more than one group are excluded and counted.

**Interpretation rules in the UI**: significance ≠ business importance; non-significance ≠ "no effect"; causal reading only with proper randomisation; warnings for small samples, few conversions, SRM and repeated looks.

---

## 6. Smart insights (`insights.py`)

A rule-based system (no machine learning). Each rule reads the computed metrics and, when its condition holds, emits an `Insight` with: title, category, priority, affected stage/segment, **observed evidence** (numbers inserted from the calculation), metrics, **possible explanations** (hypotheses picked from a topic library by stage name: checkout, cart, registration, …), **suggested investigation**, and **limitations**.

| # | Rule | Condition | Priority |
|---|---|---|---|
| 1 | Highest drop-off | always (if funnel has entrants) | high ≥ 60%, medium ≥ 30% |
| 2 | Largest absolute loss | different transition from #1 | medium |
| 3 | Slow step | slow-transition rule (§2) | medium |
| 4 | Weak segment (device / source / country) | significant after Holm, ≥ 15% relatively lower | high if ≥ 30% lower |
| 5 | Trend change | p < α on recent vs earlier periods | high if ≥ 20% relative decline |
| 6 | Retention decline | week-1 retention lower in later cohorts, p < α | high if ≥ 20% relative |
| 7 | Experiment | exactly two groups in data | medium if significant, else low |
| 8 | Error events | `error_code` present; users with errors convert less | high if p < 0.05 and ≥ 30% lower |
| 9 | Data quality | any rows removed/flagged | high if ≥ 5% rows removed |
| 10 | Insufficient sample | < 100 entrants | high if < 30 |

---

## 7. Reports and CSV safety (`reporting.py`)

- HTML report: self-contained (inline CSS, no JavaScript, no CDN), every user-supplied string is HTML-escaped, print-friendly CSS. PDF = browser *Print → Save as PDF*.
- **CSV formula injection**: any text cell starting with `= + - @`, tab, CR or LF is prefixed with `'`, so spreadsheets display it as text. Numeric cells are not changed (negative numbers stay numbers). Files are written as UTF-8 with BOM for Excel.

---

## 8. SQL usage (`sql_queries.py`)

DuckDB runs SQL directly on the in-memory DataFrame:

- Dashboard KPIs (unique users, events, active users in the last 7 days, users active on 2+ days) and daily activity.
- `sequential_funnel_sql`: an **independent** funnel implementation using a global `ROW_NUMBER() OVER (ORDER BY timestamp, _row)` and one CTE per stage:

```sql
WITH ordered AS (
  SELECT user_id, event_name, ROW_NUMBER() OVER (ORDER BY timestamp, _row) AS ord FROM events),
s1 AS (SELECT user_id, MIN(ord) AS ord FROM ordered WHERE event_name = ? GROUP BY user_id),
s2 AS (SELECT p.user_id, MIN(o.ord) AS ord
       FROM s1 p JOIN ordered o ON o.user_id = p.user_id AND o.ord > p.ord AND o.event_name = ?
       GROUP BY p.user_id)
-- ... one CTE per stage
SELECT (SELECT COUNT(*) FROM s1), (SELECT COUNT(*) FROM s2), ...
```

Tests assert that it returns exactly the same stage counts as the Python engine (no window) on the hand-verifiable dataset and the full demo dataset.

---

## 9. Known methodological limitations

- Funnels measure behaviour, not causes; insights are hypotheses.
- "Furthest attempt" attribution means returning users get more chances to convert; the *new vs returning* comparison is descriptive, not causal.
- Segment attribution uses the entry event only.
- Statistical tests assume independent observations; sessions of the same user are not independent in session-based mode.
- No correction for repeated looks (peeking) in A/B tests; the UI warns about it.
- Timestamps without time zones are assumed consistent.
