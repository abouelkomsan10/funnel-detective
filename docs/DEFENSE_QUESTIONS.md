# Technical Interview Questions and Answers

Fifteen questions a university or technical interviewer is likely to ask, with answers grounded in the actual implementation.

---

**1. What problem does Funnel Detective solve, and why not just count events?**
It finds where users drop out of a multi-step process. Counting events independently ignores order, identity and time: a purchase logged before a visit, a user who only purchased, or five repeated views are all counted. On my controlled 10-user dataset naive counting gave 66.7% conversion while the correct sequential value was 33.3%, and the naive "funnel" was not even monotonic.

**2. Explain your funnel algorithm.**
Per user, I keep only funnel events, sort by timestamp then file row, and treat every first-stage event as a possible start. From a start I walk forward and greedily match the earliest next required stage, within the window if one is set. I keep the attempt that reaches the furthest stage (earliest start on ties). Each user counts at most once per stage. It runs on NumPy arrays per user and processes the 45k-event demo in under a second.

**3. Why greedy matching? Could it miss a better path?**
For subsequence matching, taking the earliest possible next event never hurts: any later choice leaves fewer events for the remaining stages. Without a window, starting from the earliest first-stage event is therefore optimal. With a window that is no longer true — a later start may fit within the window — so I try every start and keep the best.

**4. How do you handle identical timestamps?**
Events are ordered by `(timestamp, original file row)`. An event with the same timestamp counts as "after" the previous stage only if it appears later in the file. It is a documented, deterministic rule, and the hand-verifiable dataset contains both cases (u9 and u10) with tests.

**5. How do you know the algorithm is correct?**
Three independent checks: (1) a hand-built dataset whose expected results I derived on paper, covering out-of-order, repeated, same-timestamp and late events; (2) an independent SQL implementation in DuckDB using `ROW_NUMBER()` and one CTE per stage, which must return identical counts (it does, on both the hand data and the full demo); (3) edge-case tests such as zero-user funnels and inclusive window boundaries.

**6. What is the difference between "highest drop-off" and "largest loss"?**
Drop-off is a rate (`1 − n_i/n_{i−1}`); loss is a count (`n_{i−1} − n_i`). Early stages have more users, so they often lose the most people even at a moderate rate. In the demo the highest rate is checkout → purchase (68.3%) but the largest loss is product_view → add_to_cart (3,300 users). They lead to different priorities, so I report both.

**7. How do you compare segments without fooling yourself?**
Each user gets the attribute from the event that started their funnel, so segments do not overlap. I compare each segment with everyone else using a pooled two-proportion z-test, show Wilson confidence intervals, apply Holm–Bonferroni correction because I test many segments, and never call a segment significant if it has fewer than the minimum sample (default 100; under 30 it is not tested at all).

**8. Why Wilson intervals and not the usual ±1.96·SE?**
The Wald interval behaves badly for small samples or rates near 0% or 100% — it can even go below zero. Wilson intervals stay within [0, 1] and have better coverage, which matters for small segments and low conversion rates.

**9. When do you use Fisher's exact test instead of the z-test?**
The z-test relies on a normal approximation that needs enough expected successes and failures. If any expected cell in the 2×2 table is below 5, I switch to Fisher's exact test automatically and tell the user why. Both are cross-checked against SciPy/statsmodels in the tests.

**10. The demo experiment was not significant on purchases. Does that mean variant B does nothing?**
No. B changed the checkout step, and at checkout the effect is significant (+3.16 pp, p = 0.0016). On final purchase the effect is diluted, and the sample-size calculator shows about 17,099 users per group would be needed to detect a 10% relative lift, more than four times what we have. Non-significance means "not enough evidence", not "no effect".

**11. How does the retention analysis avoid underestimating recent cohorts?**
Right-censoring: a user only enters the denominator for day N if the data actually covers their day N. Users who joined three days before the data ends are excluded from Day-7 retention rather than counted as churned. In the cohort heatmap those cells are empty, not 0%.

**12. How are trends tested, and what is an "incomplete period"?**
A period is incomplete if its users have not yet had the full conversion window before the data ends; their rate is biased downwards, so I exclude them. I compare the most recent third of complete periods with earlier ones using a z-test. A first-half/second-half split diluted recent regressions, so I changed the design and documented the decision.

**13. Why rule-based insights instead of AI?**
Because every statement must be traceable to a calculation. Each rule has an explicit condition and inserts real numbers into the evidence. Explanations are labelled as hypotheses, each insight lists limitations, and the logic is unit-tested. An LLM could produce fluent but unverifiable causal claims, which is exactly what the tool is designed to avoid.

**14. What security and privacy measures are there?**
Data is processed locally in memory with no network calls and Streamlit telemetry disabled, and locally the server listens on `localhost` only — by default Streamlit would also accept connections from the local network. On the public online demo, files are processed in the cloud server's memory, never written to disk by the app, and results are cached for at most one hour; the app tells visitors not to upload personal data there. Event and file names are HTML-escaped in the interface and in reports (tested in the browser with an `<img onerror=…>` event name), and `.xlsx` files are parsed with `defusedxml` to block malicious XML. CSV exports neutralise spreadsheet formula injection by prefixing cells that start with `=`, `+`, `-`, `@` or control characters. Large uploads are capped at 200 MB.

**15. What would you improve next?**
Automated UI tests (e.g. Playwright), persistence of uploaded datasets across browser refreshes, sequential or Bayesian A/B testing to handle peeking, configurable attribution rules (first-touch vs last-touch), path analysis between stages, and a benchmark on millions of events (possibly moving the funnel matcher fully into SQL or a compiled routine).

---

### Bonus questions

**Why Streamlit and not React + an API?** For a single-user analytical tool, Streamlit gives an interactive UI in the same language as the analysis, with one launch command. Keeping `core/` free of UI code means the logic could later be reused behind an API.

**What was the hardest bug?** After uploading a file, every page showed "no events match the filters". The browser re-sends each widget's last value, so the demo dataset's date range was being applied to the uploaded data. I fixed it by scoping widget keys to the dataset and resetting filters through a key generation counter.
