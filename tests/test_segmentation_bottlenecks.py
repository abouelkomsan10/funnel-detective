"""Segmentation, bottleneck detection and statistical helpers."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from core.bottlenecks import detect_bottlenecks
from core.funnel_engine import FunnelConfig, run_funnel
from core.segmentation import MISSING_LABEL, USER_TYPE, assign_segments, compare_segments, sample_flag
from core.stats_utils import holm_adjust, two_proportion_ztest, wilson_interval
from tests.conftest import ECOMMERCE, make_events


def test_device_segments_on_hand_dataset(hand_events):
    result = run_funnel(hand_events, FunnelConfig(tuple(ECOMMERCE)))
    comparison = compare_segments(result, hand_events, "device_type")
    table = comparison.table.set_index("segment")
    assert table.loc["desktop", "entities"] == 5 and table.loc["desktop", "converted"] == 3
    assert table.loc["mobile", "entities"] == 4 and table.loc["mobile", "converted"] == 0
    # Both segments are below 30 entities: flagged and never significant.
    assert set(table["sample_flag"]) == {"insufficient"}
    assert not table["significant"].any()
    assert table["p_value"].isna().all()


def test_segment_assigned_from_funnel_entry_event():
    cols = ("user_id", "timestamp", "event_name", "device_type")
    events = make_events([
        ("a", "2026-01-01 10:00", "visit", "mobile"),
        ("a", "2026-01-01 10:05", "purchase", "desktop"),  # device changed after entry
        ("b", "2026-01-01 11:00", "visit", None),
        ("b", "2026-01-01 11:05", "purchase", "desktop"),
    ], cols)
    result = run_funnel(events, FunnelConfig(("visit", "purchase")))
    labels = dict(zip(result.entities["entity_id"], assign_segments(result, events, "device_type")))
    assert labels == {"a": "mobile", "b": MISSING_LABEL}


def test_new_vs_returning_user_type():
    events = make_events([
        ("old", "2026-01-01 10:00", "browse"),
        ("old", "2026-01-03 10:00", "visit"),
        ("new", "2026-01-03 10:00", "visit"),
    ])
    result = run_funnel(events, FunnelConfig(("visit", "purchase")))
    labels = dict(zip(result.entities["entity_id"], assign_segments(result, events, USER_TYPE)))
    assert labels == {"old": "returning", "new": "new"}


def test_segment_rates_sum_to_overall(demo_ecommerce):
    events, _ = demo_ecommerce
    result = run_funnel(events, FunnelConfig(tuple(ECOMMERCE), window=pd.Timedelta(days=7)))
    table = compare_segments(result, events, "device_type").table
    assert table["entities"].sum() == result.n_entered
    assert table["converted"].sum() == result.n_converted
    mobile = table.set_index("segment").loc["mobile"]
    assert mobile["significant"] and mobile["difference_vs_rest"] < 0  # planted pattern is detected


def test_sample_flags():
    assert sample_flag(10) == "insufficient"
    assert sample_flag(50) == "small"
    assert sample_flag(500) == "ok"


def test_holm_adjustment():
    adjusted = holm_adjust([0.01, 0.04, 0.03, float("nan")])
    assert adjusted[0] == pytest.approx(0.03)
    assert adjusted[2] == pytest.approx(0.06)
    assert adjusted[1] == pytest.approx(0.06)  # monotone: never below a smaller p's adjustment
    assert math.isnan(adjusted[3])


def test_wilson_and_ztest_edge_cases():
    assert all(math.isnan(v) for v in wilson_interval(0, 0))
    low, high = wilson_interval(0, 10)
    assert low == 0 and 0 < high < 0.35
    z, p = two_proportion_ztest(0, 10, 0, 10)
    assert math.isnan(z) and math.isnan(p)


def _synthetic_funnel_events(rates: list[float], n: int = 1000, seed: int = 1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for u in range(n):
        t = pd.Timestamp("2026-01-01") + pd.Timedelta(minutes=u)
        rows.append((f"u{u}", t, "s0"))
        for i, rate in enumerate(rates):
            if rng.random() >= rate:
                break
            t = t + pd.Timedelta(seconds=600 if i == 2 else 30)
            rows.append((f"u{u}", t, f"s{i + 1}"))
    return make_events(rows)


def test_bottleneck_concepts_are_distinct():
    # s0->s1 loses ~500 of 1000 users (50%); s2->s3 loses only ~360 but at the highest rate (80%).
    events = _synthetic_funnel_events([0.5, 0.9, 0.2])
    result = run_funnel(events, FunnelConfig(("s0", "s1", "s2", "s3")))
    report = detect_bottlenecks(result)
    assert report.largest_absolute_loss["transition"] == "s0 → s1"
    assert report.highest_drop_off["transition"] == "s2 → s3"
    assert [s["transition"] for s in report.slow_transitions] == ["s2 → s3"]


def test_bottlenecks_on_hand_dataset(hand_events):
    report = detect_bottlenecks(run_funnel(hand_events, FunnelConfig(tuple(ECOMMERCE))))
    assert report.highest_drop_off["transition"] == "product_view → add_to_cart"
    assert report.largest_absolute_loss["transition"] == "product_view → add_to_cart"
    assert report.trend_change is None  # too few periods to assess a trend


def test_demo_bottleneck_and_transition_trend(demo_ecommerce):
    events, _ = demo_ecommerce
    report = detect_bottlenecks(run_funnel(events, FunnelConfig(tuple(ECOMMERCE), window=pd.Timedelta(days=7))))
    assert report.highest_drop_off["transition"] == "checkout → purchase"
    assert report.largest_absolute_loss["transition"] == "product_view → add_to_cart"
    change = report.transition_trend_change
    assert change is not None and change.change < 0 and change.p_value < 0.05  # planted payment problem
