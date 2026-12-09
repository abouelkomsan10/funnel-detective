"""Cohort retention analysis.

Definitions (also in docs/ANALYTICAL_METHODOLOGY.md)
-----------------------------------------------------
* **Activity**: any event whose name is in the selected activity events (or
  any event when none is selected).
* **Cohort date**: the calendar day of a user's first observed activity.
* **Day N** (``N = (activity day − cohort day)`` in calendar days).
* **Exact Day-N retention**: share of users active on exactly day N.
* **Rolling Day-N retention** ("unbounded"): share of users active on day N
  or any later day.
* **Eligibility / censoring**: a user only counts in the denominator for Day N
  when the data covers their day N, i.e. ``cohort day + N <= last observed
  day``. Users whose observation period is too short are *excluded*, never
  counted as churned.
* **Weekly cohorts**: users grouped by the Monday of their cohort week. Week k
  retention = share of users active between day ``7k`` and ``7k + 6`` after
  their own cohort day, among users for whom that whole week is observed
  (week 0 is always observable because it contains the first day).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from core.formatting import safe_div

RETENTION_DAYS = (1, 7, 14, 30)


def activity_days(events: pd.DataFrame, activity_events: list[str] | None = None) -> pd.DataFrame:
    """Distinct (user, active day) pairs with each user's cohort day and day offset."""
    data = events
    if activity_events:
        data = events[events["event_name"].isin(activity_events)]
    if data.empty:
        return pd.DataFrame(columns=["user_id", "day", "cohort_day", "day_offset"])
    days = data[["user_id"]].assign(day=data["timestamp"].dt.normalize()).drop_duplicates()
    cohort = days.groupby("user_id")["day"].transform("min")
    days = days.assign(cohort_day=cohort)
    days["day_offset"] = (days["day"] - days["cohort_day"]).dt.days.astype(int)
    return days.reset_index(drop=True)


def retention_table(days: pd.DataFrame, day_numbers: list[int] | tuple[int, ...], mode: str = "exact",
                    last_day: pd.Timestamp | None = None) -> pd.DataFrame:
    """Day-N retention for several N with right-censoring (vectorised).

    ``days`` is the output of :func:`activity_days`. A user is eligible for
    day N when ``cohort_day + N <= last_day``.
    """
    columns = ["day", "eligible", "retained", "rate"]
    if days.empty:
        return pd.DataFrame([{"day": n, "eligible": 0, "retained": 0, "rate": float("nan")} for n in day_numbers],
                            columns=columns)
    last_day = last_day if last_day is not None else days["day"].max()
    per_user = days.groupby("user_id").agg(cohort_day=("cohort_day", "first"), max_offset=("day_offset", "max"))
    observed = (last_day - per_user["cohort_day"]).dt.days.to_numpy()
    max_offset = per_user["max_offset"].to_numpy()
    offsets = days["day_offset"].to_numpy()
    observed_per_row = (last_day - days["cohort_day"]).dt.days.to_numpy()
    rows = []
    for n in day_numbers:
        eligible_users = observed >= n
        eligible = int(eligible_users.sum())
        if mode == "rolling":
            retained = int((eligible_users & (max_offset >= n)).sum())
        else:
            # (user, day) pairs are unique, so counting rows counts users.
            retained = int(((offsets == n) & (observed_per_row >= n)).sum())
        rows.append({"day": n, "eligible": eligible, "retained": retained, "rate": safe_div(retained, eligible)})
    return pd.DataFrame(rows, columns=columns)


def day_n_retention(days: pd.DataFrame, n: int, last_day: pd.Timestamp, mode: str = "exact") -> dict:
    """Retention for a single day ``n`` with right-censoring."""
    return retention_table(days, [n], mode, last_day).iloc[0].to_dict()


def retention_summary(events: pd.DataFrame, activity_events: list[str] | None = None,
                      mode: str = "exact", days_list: tuple[int, ...] = RETENTION_DAYS) -> pd.DataFrame:
    days = activity_days(events, activity_events)
    if days.empty:
        return pd.DataFrame(columns=["day", "eligible", "retained", "rate"])
    return retention_table(days, days_list, mode)


def retention_curve(events: pd.DataFrame, activity_events: list[str] | None = None,
                    max_day: int = 30, mode: str = "exact") -> pd.DataFrame:
    """Day 0..max_day retention curve with censoring applied per day."""
    days = activity_days(events, activity_events)
    if days.empty:
        return pd.DataFrame(columns=["day", "eligible", "retained", "rate"])
    return retention_table(days, list(range(0, max_day + 1)), mode)


def weekly_cohort_matrix(events: pd.DataFrame, activity_events: list[str] | None = None,
                         max_weeks: int = 8) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Weekly cohort retention.

    Returns ``(rates, retained_counts, eligible_counts)``: each indexed by cohort
    week start (Monday) with columns ``0..max_weeks``. Cells that are not yet
    observable are NaN in ``rates``.
    """
    days = activity_days(events, activity_events)
    if days.empty:
        empty = pd.DataFrame()
        return empty, empty, empty
    last_day = days["day"].max()
    days = days.assign(week_offset=days["day_offset"] // 7)
    users = days.groupby("user_id")["cohort_day"].first().to_frame()
    users["cohort_week"] = users["cohort_day"].dt.to_period("W-SUN").dt.start_time
    # Number of complete weeks observed after each user's own cohort day.
    users["observed_weeks"] = ((last_day - users["cohort_day"]).dt.days + 1) // 7

    active = days[days["week_offset"] <= max_weeks].drop_duplicates(["user_id", "week_offset"])
    active = active.join(users[["cohort_week", "observed_weeks"]], on="user_id")
    # Week 0 always contains the user's first day, so it is always observable.
    active = active[(active["week_offset"] < active["observed_weeks"]) | (active["week_offset"] == 0)]

    weeks = list(range(0, max_weeks + 1))
    cohort_index = sorted(users["cohort_week"].unique())
    eligible = pd.DataFrame(0, index=cohort_index, columns=weeks, dtype=float)
    retained = pd.DataFrame(0, index=cohort_index, columns=weeks, dtype=float)
    for w in weeks:
        elig = users[(users["observed_weeks"] > w) | (w == 0)].groupby("cohort_week").size()
        eligible.loc[elig.index, w] = elig.values
        ret = active[active["week_offset"] == w].groupby("cohort_week")["user_id"].nunique()
        retained.loc[ret.index, w] = ret.values
    rates = retained / eligible.replace(0, np.nan)
    rates.index.name = retained.index.name = eligible.index.name = "cohort_week"
    return rates, retained, eligible


def cohort_sizes(events: pd.DataFrame, activity_events: list[str] | None = None) -> pd.Series:
    days = activity_days(events, activity_events)
    if days.empty:
        return pd.Series(dtype=int)
    users = days.groupby("user_id")["cohort_day"].first()
    return users.dt.to_period("W-SUN").dt.start_time.value_counts().sort_index()


def returning_user_trend(events: pd.DataFrame, activity_events: list[str] | None = None) -> pd.DataFrame:
    """Per week: active users, and how many of them were first seen in an earlier week."""
    days = activity_days(events, activity_events)
    if days.empty:
        return pd.DataFrame(columns=["week", "active_users", "returning_users", "returning_share"])
    days = days.assign(week=days["day"].dt.to_period("W-SUN").dt.start_time,
                       cohort_week=days["cohort_day"].dt.to_period("W-SUN").dt.start_time)
    weekly = days.drop_duplicates(["user_id", "week"])
    weekly = weekly.assign(is_returning=(weekly["cohort_week"] < weekly["week"]).astype(int))
    agg = weekly.groupby("week").agg(
        active_users=("user_id", "nunique"),
        returning_users=("is_returning", "sum"),
    ).reset_index()
    agg["returning_share"] = agg["returning_users"] / agg["active_users"]
    return agg


def week1_retention_trend(rates: pd.DataFrame, retained: pd.DataFrame, eligible: pd.DataFrame,
                          week: int = 1) -> pd.DataFrame:
    """Week-``week`` retention per cohort, restricted to observable cohorts."""
    if rates.empty or week not in rates.columns:
        return pd.DataFrame(columns=["cohort_week", "eligible", "retained", "rate"])
    out = pd.DataFrame({
        "cohort_week": rates.index,
        "eligible": eligible[week].values,
        "retained": retained[week].values,
        "rate": rates[week].values,
    })
    return out[out["eligible"] > 0].reset_index(drop=True)
