"""Insight generation, report building and CSV safety."""

from __future__ import annotations

import io

import pandas as pd
import pytest

from core.bottlenecks import detect_bottlenecks
from core.formatting import fmt_duration, fmt_int, fmt_pct
from core.funnel_engine import FunnelConfig, run_funnel
from core.insights import generate_insights, stage_topic
from core.reporting import ReportContent, build_html_report, sanitize_cell, sanitize_dataframe, to_safe_csv
from core.retention import retention_summary
from core.segmentation import compare_segments
from tests.conftest import ECOMMERCE, make_events

REQUIRED_FIELDS = ("title", "priority", "affected", "evidence", "limitations", "category")


@pytest.fixture(scope="module")
def demo_insights(demo_ecommerce):
    events, report = demo_ecommerce
    result = run_funnel(events, FunnelConfig(tuple(ECOMMERCE), window=pd.Timedelta(days=7)))
    return result, generate_insights(result, events, "en", validation=report, all_events=events)


def test_demo_insights_detect_planted_patterns(demo_insights):
    result, insights = demo_insights
    rules = {i.rule: i for i in insights}
    assert rules["highest_drop_off"].affected == "checkout → purchase"
    assert "mobile" in rules["segment_device_type"].affected
    assert "segment_traffic_source" in rules
    assert "error_events" in rules
    assert "slow_transition" in rules
    assert "trend_decline_transition" in rules
    assert "data_quality" in rules


def test_every_insight_has_required_content(demo_insights):
    _, insights = demo_insights
    assert insights, "expected insights on the demo dataset"
    for ins in insights:
        for name in REQUIRED_FIELDS:
            assert getattr(ins, name), f"{ins.rule} has empty {name}"
        assert ins.metrics, f"{ins.rule} has no metrics"
        assert ins.investigation, f"{ins.rule} has no investigation steps"
        assert ins.priority in {"high", "medium", "low"}
        assert "{" not in ins.evidence and "}" not in ins.evidence  # all placeholders filled


def test_insight_evidence_uses_actual_numbers(demo_insights):
    result, insights = demo_insights
    top = next(i for i in insights if i.rule == "highest_drop_off")
    row = result.transitions.set_index("transition").loc["checkout → purchase"]
    assert fmt_pct(row["drop_off_rate"]) in top.evidence
    assert fmt_int(row["entered"]) in top.evidence


def test_insights_sorted_by_priority(demo_insights):
    _, insights = demo_insights
    order = {"high": 0, "medium": 1, "low": 2}
    assert [order[i.priority] for i in insights] == sorted(order[i.priority] for i in insights)


def test_small_sample_insight(hand_events):
    result = run_funnel(hand_events, FunnelConfig(tuple(ECOMMERCE)))
    insights = generate_insights(result, hand_events, "en")
    sample = next(i for i in insights if i.rule == "insufficient_sample")
    assert sample.priority == "high" and "9" in sample.evidence


def test_russian_insights(hand_events):
    result = run_funnel(hand_events, FunnelConfig(tuple(ECOMMERCE)))
    insights = generate_insights(result, hand_events, "ru")
    assert any("отток" in i.title.lower() for i in insights)
    assert all(i.limitations for i in insights)


@pytest.mark.parametrize("seconds, text", [
    (0, "0s"), (59.6, "1m 00s"), (959.7, "16m 00s"), (3599.6, "1h 00m"), (5400, "1h 30m"),
    (3 * 86400, "3d"), (3.5 * 86400, "3.5d"), (float("nan"), "—"), (-5, "—"),
])
def test_duration_formatting(seconds, text):
    assert fmt_duration(seconds) == text


def test_stage_topics():
    assert stage_topic("checkout") == "checkout"
    assert stage_topic("add_to_cart") == "cart"
    assert stage_topic("registration") == "registration"
    assert stage_topic("something_else") == "generic"


@pytest.mark.parametrize("value, expected", [
    ("=SUM(A1:A2)", "'=SUM(A1:A2)"), ("+1+1", "'+1+1"), ("-2+3", "'-2+3"), ("@cmd", "'@cmd"),
    ("\tx", "'\tx"), ("normal", "normal"), (-5, -5), (3.5, 3.5),
])
def test_formula_injection_sanitizing(value, expected):
    assert sanitize_cell(value) == expected


def test_safe_csv_roundtrip():
    df = pd.DataFrame({"name": ["=HYPERLINK(\"http://x\")", "ok"], "value": [-1, 2]})
    text = to_safe_csv(df).decode("utf-8-sig")
    parsed = pd.read_csv(io.StringIO(text))
    assert parsed.loc[0, "name"].startswith("'=")
    assert parsed["value"].tolist() == [-1, 2]
    assert sanitize_dataframe(pd.DataFrame({"=bad": [1]})).columns[0] == "'=bad"


def _report(events, result, lang="en"):
    bottlenecks = detect_bottlenecks(result)
    return build_html_report(ReportContent(
        lang=lang, dataset_name="test", is_synthetic=True, source_description="unit test",
        date_range="2026-01-01 – 2026-01-05", filters_description="none", validation=None,
        result=result, bottlenecks=bottlenecks, insights=generate_insights(result, events, lang),
        segment_comparisons=[compare_segments(result, events, "device_type")] if "device_type" in events else [],
        retention_summary=retention_summary(events), total_users=events["user_id"].nunique(),
        total_events=len(events)))


def test_html_report_contains_calculated_values(hand_events):
    result = run_funnel(hand_events, FunnelConfig(tuple(ECOMMERCE)))
    html = _report(hand_events, result)
    assert html.startswith("<!DOCTYPE html>")
    assert fmt_pct(result.overall_conversion) in html
    assert fmt_duration(result.median_time_to_convert) in html
    assert "product_view → add_to_cart" in html
    assert "SYNTHETIC" in html
    assert "<script" not in html.lower()


def test_html_report_escapes_user_content():
    events = make_events([("u1", "2026-01-01 10:00", "<script>alert(1)</script>"),
                          ("u1", "2026-01-01 10:01", "buy")])
    result = run_funnel(events, FunnelConfig(("<script>alert(1)</script>", "buy")))
    html = _report(events, result)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


def test_russian_report(hand_events):
    result = run_funnel(hand_events, FunnelConfig(tuple(ECOMMERCE)))
    html = _report(hand_events, result, "ru")
    assert "аналитический отчёт" in html
