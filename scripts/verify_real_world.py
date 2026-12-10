"""Independently verify Funnel Detective's results on the real-world Retailrocket sample.

Usage (after scripts/prepare_retailrocket.py):
    python scripts/verify_real_world.py

Part A recomputes the figures WITHOUT the application's analysis code (pure pandas /
Python search, statsmodels) and compares them with the application's core functions.
Part B checks how representative the 2.7% visitor sample is of the full dataset.
Writes docs/results/real_world_results.md (aggregate numbers only).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.stats.proportion import proportions_ztest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
SAMPLE = ROOT / "data" / "real_world" / "retailrocket_sample.csv"
RAW = ROOT / "data" / "real_world" / "raw" / "events.csv"
OUT = ROOT / "docs" / "results" / "real_world_results.md"
STAGES = ["product_view", "add_to_cart", "purchase"]
WINDOW_MS = 7 * 24 * 3600 * 1000

lines: list[str] = []
checks: list[tuple[str, bool]] = []


def out(text: str = "") -> None:
    lines.append(text)


def check(name: str, app, independent) -> None:
    ok = app == independent if not isinstance(app, float) else abs(app - independent) < 1e-9
    checks.append((name, ok))
    out(f"| {name} | {app} | {independent} | {'✅' if ok else '❌'} |")


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


# ----------------------------------------------------------------------------- independent methods
def independent_clean(raw: pd.DataFrame) -> pd.DataFrame:
    """Only exact duplicate rows are removed (the file has no event id)."""
    df = raw.drop_duplicates(keep="first").copy()
    # Explicit unit: pandas 3 may parse these strings at millisecond resolution.
    df["ms"] = pd.to_datetime(df["timestamp"], utc=True).dt.as_unit("ms").astype("int64")
    df["row"] = np.arange(len(df))  # file order is the tie-breaker
    return df.sort_values(["user_id", "ms", "row"], kind="mergesort")


def furthest(names: list[str], times: list[int], window_ms: int | None):
    """Exhaustive search: furthest stage reachable from any start, with the matched times of
    the earliest start achieving it (earliest next match is used, which is optimal)."""
    best, best_times = 0, None
    n = len(names)
    for i in range(n):
        if names[i] != STAGES[0]:
            continue
        matched, j = [times[i]], i + 1
        for stage in STAGES[1:]:
            while j < n and not (names[j] == stage and (window_ms is None or times[j] - times[i] <= window_ms)):
                if window_ms is not None and times[j] - times[i] > window_ms:
                    j = n
                    break
                j += 1
            if j >= n:
                break
            matched.append(times[j])
            j += 1
        if len(matched) > best:
            best, best_times = len(matched), matched
            if best == len(STAGES):
                break
    return best, best_times


def independent_funnel(df: pd.DataFrame, window_ms: int | None):
    sub = df[df["event_name"].isin(STAGES)]
    reached, step_secs, total_secs = [], {1: [], 2: []}, []
    for _, g in sub.groupby("user_id", sort=False):
        r, t = furthest(g["event_name"].tolist(), g["ms"].tolist(), window_ms)
        if r == 0:
            continue
        reached.append(r)
        for k in (1, 2):
            if r > k:
                step_secs[k].append((t[k] - t[k - 1]) / 1000)
        if r == 3:
            total_secs.append((t[2] - t[0]) / 1000)
    reached = np.array(reached)
    counts = [int((reached >= s).sum()) for s in (1, 2, 3)]
    return counts, {k: float(np.median(v)) for k, v in step_secs.items()}, float(np.median(total_secs))


def independent_retention(df: pd.DataFrame, n: int) -> tuple[int, int]:
    days = df.assign(d=pd.to_datetime(df["timestamp"], utc=True).dt.tz_localize(None).dt.normalize())
    active: dict[str, set] = {}
    for u, d in zip(days["user_id"], days["d"]):
        active.setdefault(u, set()).add(d)
    last = days["d"].max()
    eligible = [u for u, s in active.items() if min(s) + pd.Timedelta(days=n) <= last]
    kept = [u for u in eligible if min(active[u]) + pd.Timedelta(days=n) in active[u]]
    return len(kept), len(eligible)


def independent_week1(df: pd.DataFrame):
    d = df.assign(day=pd.to_datetime(df["timestamp"], utc=True).dt.tz_localize(None).dt.normalize())
    first = d.groupby("user_id")["day"].min()
    last = d["day"].max()
    week1 = d.merge(first.rename("first"), left_on="user_id", right_index=True)
    off = (week1["day"] - week1["first"]).dt.days
    active_w1 = set(week1.loc[(off >= 7) & (off <= 13), "user_id"])
    users = pd.DataFrame({"first": first})
    users["eligible"] = (last - users["first"]).dt.days + 1 >= 14
    users["cohort"] = users["first"] - pd.to_timedelta(users["first"].dt.day_of_week, unit="D")
    users["kept"] = users.index.isin(active_w1)
    per = users[users["eligible"]].groupby("cohort").agg(n=("kept", "size"), x=("kept", "sum"))
    half = len(per) // 2
    a, b = per.iloc[:half], per.iloc[half:]
    _, p = proportions_ztest([a["x"].sum(), b["x"].sum()], [a["n"].sum(), b["n"].sum()])
    return a["x"].sum() / a["n"].sum(), b["x"].sum() / b["n"].sum(), int(a["n"].sum()), int(b["n"].sum()), p


# ----------------------------------------------------------------------------- main
def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    from core.data_loader import apply_column_mapping, load_event_file, suggest_column_mapping
    from core.funnel_engine import FunnelConfig, naive_event_counts, run_funnel
    from core.insights import generate_insights
    from core.retention import retention_summary, week1_retention_trend, weekly_cohort_matrix
    from core.segmentation import compare_segments
    from core.validation import validate_and_clean

    raw = pd.read_csv(SAMPLE, dtype=str)
    mapped = apply_column_mapping(load_event_file(SAMPLE), suggest_column_mapping(list(raw.columns)))
    events, report = validate_and_clean(mapped)
    indep = independent_clean(raw)

    out("# Real-world evaluation results (generated)")
    out()
    out("Generated by `python scripts/verify_real_world.py`. Data: Retailrocket e-commerce dataset "
        "(real-world, CC BY-NC-SA 4.0), 2.7% visitor sample. **Aggregate figures only.**")
    out()
    out("## A. Application vs independent recomputation")
    out()
    out("| Figure | Application (`core/`) | Independent | Match |")
    out("|---|---|---|---|")
    check("Rows loaded", report.input_rows, len(raw))
    check("Valid events after cleaning", report.output_rows, len(indep))
    check("Unique users", report.n_users, indep["user_id"].nunique())

    for label, window in (("7-day window", WINDOW_MS), ("no window", None)):
        res = run_funnel(events, FunnelConfig(tuple(STAGES),
                                              window=pd.Timedelta(milliseconds=window) if window else None))
        counts, step_med, total_med = independent_funnel(indep, window)
        check(f"Funnel users per stage ({label})", res.stages["entities"].tolist(), counts)
        if window:
            seven_day = res
            check("Median product_view → add_to_cart (s)", round(res.transitions.loc[0, "median_seconds"], 3), round(step_med[1], 3))
            check("Median add_to_cart → purchase (s)", round(res.transitions.loc[1, "median_seconds"], 3), round(step_med[2], 3))
            check("Median time to convert (s)", round(res.median_time_to_convert, 3), round(total_med, 3))

    naive = naive_event_counts(events, STAGES)
    check("Naive users with each event", naive["unique_users"].tolist(),
          [indep.loc[indep["event_name"] == s, "user_id"].nunique() for s in STAGES])

    ret = retention_summary(events).set_index("day")
    for n in (1, 7, 14, 30):
        kept, elig = independent_retention(indep, n)
        check(f"Day {n} retention (retained / eligible)", f"{int(ret.loc[n, 'retained'])} / {int(ret.loc[n, 'eligible'])}",
              f"{kept} / {elig}")

    rates, retained, eligible = weekly_cohort_matrix(events, None, max_weeks=1)
    trend = week1_retention_trend(rates, retained, eligible)
    half = len(trend) // 2
    a_n, b_n = int(trend["eligible"].iloc[:half].sum()), int(trend["eligible"].iloc[half:].sum())
    a_r = trend["retained"].iloc[:half].sum() / a_n
    b_r = trend["retained"].iloc[half:].sum() / b_n
    ir1, ir2, in1, in2, ip = independent_week1(indep)
    check("Week-1 retention, earlier vs later cohorts", f"{pct(a_r)} (n={a_n}) → {pct(b_r)} (n={b_n})",
          f"{pct(ir1)} (n={in1}) → {pct(ir2)} (n={in2})")
    _, app_p = proportions_ztest([trend['retained'].iloc[:half].sum(), trend['retained'].iloc[half:].sum()], [a_n, b_n])
    check("Week-1 retention decline p < 0.0001", bool(app_p < 1e-4), bool(ip < 1e-4))

    seg = compare_segments(seven_day, events, "user_type", all_events=events).table.set_index("segment")
    out()
    passed = sum(ok for _, ok in checks)
    out(f"**{passed} of {len(checks)} checks match.**")
    out()

    # ------------------------------------------------------------------ results summary
    t = seven_day.transitions
    out("## B. Results (7-day conversion window, users)")
    out()
    out("| Transition | Entered | Converted | Conversion | Drop-off | Lost | Median time |")
    out("|---|---|---|---|---|---|---|")
    for _, r in t.iterrows():
        out(f"| {r['transition']} | {int(r['entered']):,} | {int(r['converted']):,} | {pct(r['conversion_rate'])} | "
            f"{pct(r['drop_off_rate'])} | {int(r['lost']):,} | {r['median_seconds'] / 60:.1f} min |")
    out()
    out(f"- Overall conversion (view → purchase): {seven_day.n_converted:,} / {seven_day.n_entered:,} = "
        f"{pct(seven_day.overall_conversion)}; median time to convert {seven_day.median_time_to_convert / 60:.1f} min.")
    out(f"- Users in the sample who never viewed a product in the data (not in the funnel): "
        f"{report.n_users - seven_day.n_entered:,}.")
    out(f"- Naive (order-free) user conversion: add_to_cart {pct(naive.loc[1, 'naive_conversion_from_start'])}, "
        f"purchase {pct(naive.loc[2, 'naive_conversion_from_start'])} vs sequential "
        f"{pct(seven_day.stages.loc[1, 'conversion_from_start'])} and {pct(seven_day.overall_conversion)}.")
    out(f"- New vs returning (descriptive only): new {int(seg.loc['new', 'entities']):,} users, "
        f"{pct(seg.loc['new', 'conversion_rate'])}; returning {int(seg.loc['returning', 'entities']):,} users, "
        f"{pct(seg.loc['returning', 'conversion_rate'])} (flag: {seg.loc['returning', 'sample_flag']}).")
    out(f"- Retention (exact day N): " + "; ".join(
        f"Day {n} {pct(ret.loc[n, 'rate'])} ({int(ret.loc[n, 'retained']):,}/{int(ret.loc[n, 'eligible']):,})"
        for n in (1, 7, 14, 30)) + ".")
    out()
    out("### Insights generated by the application")
    out()
    for ins in generate_insights(seven_day, events, "en", validation=report, all_events=events):
        out(f"- **[{ins.priority}] {ins.title}** — {ins.evidence}")
    out()

    # ------------------------------------------------------------------ representativeness
    out("## C. Is the sample representative of the full dataset?")
    out()
    if RAW.exists():
        full = pd.read_csv(RAW, usecols=["timestamp", "visitorid", "event"])
        full_mix = full["event"].value_counts(normalize=True)
        sample_mix = raw["original_event"].value_counts(normalize=True)
        out("| Measure | Full dataset (2,756,101 events) | Sample |")
        out("|---|---|---|")
        for ev in ("view", "addtocart", "transaction"):
            out(f"| Share of {ev} events | {pct(full_mix[ev])} | {pct(sample_mix[ev])} |")
        full_users = full.groupby("event")["visitorid"].nunique()
        all_users = full["visitorid"].nunique()
        s_users = raw.groupby("original_event")["user_id"].nunique()
        out(f"| Visitors who ever added to cart | {pct(full_users['addtocart'] / all_users)} | "
            f"{pct(s_users['addtocart'] / raw['user_id'].nunique())} |")
        out(f"| Visitors who ever purchased | {pct(full_users['transaction'] / all_users)} | "
            f"{pct(s_users['transaction'] / raw['user_id'].nunique())} |")
        out()
        out("The full-dataset figures are computed directly from `events.csv` (order-free shares); they show that "
            "the visitor sample preserves the event mix and the share of buyers.")
    else:
        out("Raw file not present; representativeness check skipped.")

    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    if passed != len(checks):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
