"""Sequential funnel algorithm tests.

The hand-verifiable dataset (data/sample/hand_verifiable_funnel.csv) contains
10 users with known outcomes; see docs/TEST_REPORT.md for the table.
"""

from __future__ import annotations

import math

import pandas as pd
import pytest

from core.funnel_engine import (ENTITY_SESSION, FunnelConfig, compute_entity_progress, conversion_trend,
                                naive_event_counts, run_funnel)
from core.sql_queries import naive_unique_users_sql, sequential_funnel_sql
from tests.conftest import ECOMMERCE, make_events

EXPECTED_REACHED = {"u1": 5, "u2": 2, "u3": 1, "u4": 2, "u5": 5, "u6": 3, "u8": 5, "u9": 2, "u10": 1}


def reached_by_user(result) -> dict[str, int]:
    return dict(zip(result.entities["entity_id"], result.entities["reached"]))


def test_hand_dataset_reached_per_user(hand_events):
    result = run_funnel(hand_events, FunnelConfig(tuple(ECOMMERCE)))
    assert reached_by_user(result) == EXPECTED_REACHED


def test_hand_dataset_stage_counts_without_window(hand_events):
    result = run_funnel(hand_events, FunnelConfig(tuple(ECOMMERCE)))
    assert result.stages["entities"].tolist() == [9, 7, 4, 3, 3]
    assert result.n_entered == 9 and result.n_converted == 3
    assert result.overall_conversion == pytest.approx(3 / 9)


def test_user_without_first_stage_is_not_counted(hand_events):
    # u7 only purchased: never entered the funnel.
    result = run_funnel(hand_events, FunnelConfig(tuple(ECOMMERCE)))
    assert "u7" not in set(result.entities["entity_id"])


def test_out_of_order_events_do_not_count(hand_events):
    result = run_funnel(hand_events, FunnelConfig(tuple(ECOMMERCE)))
    reached = reached_by_user(result)
    assert reached["u3"] == 1  # every event happened before the visit
    assert reached["u4"] == 2  # add_to_cart happened before product_view


def test_repeated_events_counted_once(hand_events):
    result = run_funnel(hand_events, FunnelConfig(tuple(ECOMMERCE)))
    reached = reached_by_user(result)
    assert reached["u6"] == 3  # three visits and two views -> one user at stage 3
    assert reached["u8"] == 5  # duplicate checkout and purchase
    assert result.entities["entity_id"].is_unique


def test_identical_timestamps_use_file_order(hand_events):
    result = run_funnel(hand_events, FunnelConfig(tuple(ECOMMERCE)))
    reached = reached_by_user(result)
    assert reached["u9"] == 2  # visit listed before product_view at the same second
    assert reached["u10"] == 1  # product_view listed before visit at the same second


def test_conversion_window_excludes_late_purchase(hand_events):
    result = run_funnel(hand_events, FunnelConfig(tuple(ECOMMERCE), window=pd.Timedelta(days=1)))
    assert reached_by_user(result)["u5"] == 4
    assert result.stages["entities"].tolist() == [9, 7, 4, 3, 2]


def test_window_is_inclusive():
    events = make_events([("a", "2026-01-01 00:00:00", "x"), ("a", "2026-01-01 01:00:00", "y")])
    exact = run_funnel(events, FunnelConfig(("x", "y"), window=pd.Timedelta(hours=1)))
    shorter = run_funnel(events, FunnelConfig(("x", "y"), window=pd.Timedelta(minutes=59)))
    assert exact.n_converted == 1
    assert shorter.n_converted == 0


def test_later_start_used_when_first_attempt_fails_window():
    # First visit has no purchase within 1 hour; a later visit converts.
    events = make_events([
        ("a", "2026-01-01 00:00:00", "visit"),
        ("a", "2026-01-02 00:00:00", "visit"),
        ("a", "2026-01-02 00:30:00", "purchase"),
    ])
    result = run_funnel(events, FunnelConfig(("visit", "purchase"), window=pd.Timedelta(hours=1)))
    assert result.n_converted == 1
    assert result.entities.iloc[0]["t0"] == pd.Timestamp("2026-01-02 00:00:00")


def test_same_event_name_in_two_stages_needs_two_events():
    events = make_events([("a", "2026-01-01 00:00:00", "view"), ("b", "2026-01-01 00:00:00", "view"),
                          ("b", "2026-01-01 00:01:00", "view")])
    result = run_funnel(events, FunnelConfig(("view", "view")))
    assert reached_by_user(result) == {"a": 1, "b": 2}


def test_transition_metrics_and_lost_users(hand_events):
    result = run_funnel(hand_events, FunnelConfig(tuple(ECOMMERCE)))
    t = result.transitions
    assert t["entered"].tolist() == [9, 7, 4, 3]
    assert t["converted"].tolist() == [7, 4, 3, 3]
    assert t["lost"].tolist() == [2, 3, 1, 0]
    assert t["conversion_rate"].tolist() == pytest.approx([7 / 9, 4 / 7, 3 / 4, 1.0])
    assert t["drop_off_rate"].tolist() == pytest.approx([2 / 9, 3 / 7, 1 / 4, 0.0])


def test_median_times(hand_events):
    result = run_funnel(hand_events, FunnelConfig(tuple(ECOMMERCE)))
    # visit -> product_view durations: 60,120,120,300,120,60,0 seconds -> median 120
    assert result.transitions.loc[0, "median_seconds"] == 120
    # converters: u1 300 s, u5 3 days, u8 360 s -> median 360 s
    assert result.median_time_to_convert == 360


def test_zero_user_funnel_is_safe(hand_events):
    result = run_funnel(hand_events, FunnelConfig(("does_not_exist", "purchase")))
    assert result.n_entered == 0
    assert result.stages["entities"].tolist() == [0, 0]
    assert math.isnan(result.overall_conversion)
    assert math.isnan(result.transitions.loc[0, "conversion_rate"])
    assert math.isnan(result.transitions.loc[0, "drop_off_rate"])
    assert any(n.startswith("missing_stage_events") for n in result.notes)


def test_session_based_funnel(hand_events):
    result = run_funnel(hand_events, FunnelConfig(tuple(ECOMMERCE), entity=ENTITY_SESSION))
    # u5's purchase was in a second session, so its first session stops at checkout.
    assert result.stages["entities"].tolist() == [9, 7, 4, 3, 2]


def test_invalid_configs_rejected():
    with pytest.raises(ValueError):
        FunnelConfig(("only_one",))
    with pytest.raises(ValueError):
        FunnelConfig(("a", "b"), window=pd.Timedelta(0))
    with pytest.raises(ValueError):
        FunnelConfig(("a", "b"), entity="team")


def test_naive_counts_overstate_conversion(hand_events):
    naive = naive_event_counts(hand_events, ECOMMERCE)
    assert naive["unique_users"].tolist() == [9, 9, 6, 5, 6]
    assert naive.loc[4, "naive_conversion_from_start"] == pytest.approx(6 / 9)
    sequential = run_funnel(hand_events, FunnelConfig(tuple(ECOMMERCE)))
    assert sequential.overall_conversion == pytest.approx(3 / 9)
    assert naive_unique_users_sql(hand_events, ECOMMERCE) == [9, 9, 6, 5, 6]


def test_sql_funnel_matches_python_on_hand_dataset(hand_events):
    assert sequential_funnel_sql(hand_events, ECOMMERCE) == [9, 7, 4, 3, 3]


def test_sql_funnel_matches_python_on_demo_dataset(demo_ecommerce):
    events, _ = demo_ecommerce
    python = run_funnel(events, FunnelConfig(tuple(ECOMMERCE))).stages["entities"].tolist()
    assert sequential_funnel_sql(events, ECOMMERCE) == python


def test_entity_progress_columns(hand_events):
    progress = compute_entity_progress(hand_events, FunnelConfig(tuple(ECOMMERCE)))
    assert {"entity_id", "user_id", "reached", "entry_row", "t0", "t4", "time_to_convert"} <= set(progress.columns)
    u2 = progress[progress["entity_id"] == "u2"].iloc[0]
    assert pd.isna(u2["t2"]) and pd.isna(u2["time_to_convert"])


def test_conversion_trend_marks_incomplete_periods(hand_events):
    result = run_funnel(hand_events, FunnelConfig(tuple(ECOMMERCE), window=pd.Timedelta(days=1)))
    trend = conversion_trend(result, "D")
    assert trend["entered"].sum() == 9
    # The last day (2026-01-05) cannot have a complete 1-day window before data ends.
    assert not trend.iloc[-1]["complete"]
