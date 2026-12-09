"""Cohort retention with right-censoring."""

from __future__ import annotations

import math

import pandas as pd
import pytest

from core.retention import (activity_days, retention_summary, returning_user_trend, week1_retention_trend,
                            weekly_cohort_matrix)
from tests.conftest import make_events

# Cohort week of 2026-03-02 (Monday): A, B, C.  D starts 03-10, E starts 03-20 (last day).
ROWS = [
    ("A", "2026-03-02 10:00", "open"), ("A", "2026-03-03 10:00", "open"), ("A", "2026-03-09 10:00", "open"),
    ("B", "2026-03-02 11:00", "open"), ("B", "2026-03-09 11:00", "open"),
    ("C", "2026-03-02 12:00", "open"),
    ("D", "2026-03-10 09:00", "open"), ("D", "2026-03-11 09:00", "open"),
    ("E", "2026-03-20 09:00", "open"), ("E", "2026-03-20 09:30", "noise"),
]


@pytest.fixture()
def events() -> pd.DataFrame:
    return make_events(ROWS)


def test_exact_day_n_retention_with_censoring(events):
    summary = retention_summary(events, mode="exact").set_index("day")
    assert summary.loc[1, "eligible"] == 4 and summary.loc[1, "retained"] == 2  # E not yet observable
    assert summary.loc[7, "eligible"] == 4 and summary.loc[7, "retained"] == 2
    assert summary.loc[14, "eligible"] == 3 and summary.loc[14, "retained"] == 0
    assert summary.loc[30, "eligible"] == 0 and math.isnan(summary.loc[30, "rate"])


def test_rolling_retention(events):
    summary = retention_summary(events, mode="rolling").set_index("day")
    assert summary.loc[1, "retained"] == 3  # A, B (day 7) and D (day 1)
    assert summary.loc[1, "rate"] == pytest.approx(0.75)


def test_activity_event_selection(events):
    days = activity_days(events, ["noise"])
    assert days["user_id"].tolist() == ["E"]


def test_weekly_cohort_matrix(events):
    rates, retained, eligible = weekly_cohort_matrix(events, max_weeks=2)
    w1 = pd.Timestamp("2026-03-02")
    assert rates.loc[w1, 0] == 1.0
    assert eligible.loc[w1, 1] == 3 and retained.loc[w1, 1] == 2
    assert rates.loc[w1, 1] == pytest.approx(2 / 3)
    # D's week 1 and E's week 1 are not yet fully observed -> not counted as churn.
    assert math.isnan(rates.loc[pd.Timestamp("2026-03-09"), 1])
    assert math.isnan(rates.loc[pd.Timestamp("2026-03-16"), 1])
    assert rates.loc[pd.Timestamp("2026-03-16"), 0] == 1.0
    trend = week1_retention_trend(rates, retained, eligible)
    assert trend["cohort_week"].tolist() == [w1]


def test_returning_user_trend(events):
    trend = returning_user_trend(events).set_index("week")
    assert trend.loc[pd.Timestamp("2026-03-02"), "returning_users"] == 0
    assert trend.loc[pd.Timestamp("2026-03-09"), "active_users"] == 3
    assert trend.loc[pd.Timestamp("2026-03-09"), "returning_users"] == 2


def test_empty_activity_is_safe(events):
    assert retention_summary(events, ["missing_event"]).empty
    rates, _, _ = weekly_cohort_matrix(events, ["missing_event"])
    assert rates.empty
