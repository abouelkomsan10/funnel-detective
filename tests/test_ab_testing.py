"""A/B test calculations, cross-checked against statsmodels and SciPy."""

from __future__ import annotations

import pytest
from scipy import stats
from statsmodels.stats.proportion import proportion_confint, proportions_ztest

from core.ab_testing import (METHOD_FISHER, METHOD_ZTEST, ABInputError, evaluate_ab_test, experiment_from_funnel,
                             required_sample_size, sample_ratio_mismatch)
from core.funnel_engine import FunnelConfig, run_funnel
from tests.conftest import ECOMMERCE


def test_ztest_matches_statsmodels():
    res = evaluate_ab_test(5000, 400, 5000, 460, alpha=0.05)
    z, p = proportions_ztest([460, 400], [5000, 5000])
    assert res.method == METHOD_ZTEST
    assert res.statistic == pytest.approx(z)
    assert res.p_value == pytest.approx(p)
    assert res.rate_a == pytest.approx(0.08) and res.rate_b == pytest.approx(0.092)
    assert res.absolute_difference == pytest.approx(0.012)
    assert res.relative_improvement == pytest.approx(0.15)
    assert res.significant == (p < 0.05)


def test_wilson_intervals_match_statsmodels():
    res = evaluate_ab_test(5000, 400, 5000, 460, alpha=0.05)
    assert res.ci_a == pytest.approx(proportion_confint(400, 5000, 0.05, method="wilson"))
    assert res.ci_b == pytest.approx(proportion_confint(460, 5000, 0.05, method="wilson"))


def test_difference_confidence_interval():
    res = evaluate_ab_test(1000, 100, 1000, 150)
    se = ((0.1 * 0.9) / 1000 + (0.15 * 0.85) / 1000) ** 0.5
    z = stats.norm.ppf(0.975)
    assert res.diff_ci == pytest.approx((0.05 - z * se, 0.05 + z * se))


def test_fisher_used_for_small_samples():
    res = evaluate_ab_test(15, 1, 15, 6)
    _, p = stats.fisher_exact([[6, 9], [1, 14]])
    assert res.method == METHOD_FISHER
    assert res.p_value == pytest.approx(p)
    assert "small_expected_counts" in res.warnings and "small_sample" in res.warnings


def test_forced_methods_and_degenerate_rates():
    assert evaluate_ab_test(1000, 50, 1000, 60, method="fisher_exact").method == METHOD_FISHER
    res = evaluate_ab_test(100, 0, 100, 0)  # z-test undefined -> Fisher, p = 1
    assert res.p_value == pytest.approx(1.0) and not res.significant


@pytest.mark.parametrize("args, code", [
    ((100, 120, 100, 10), "conversions_exceed_users"),
    ((0, 0, 100, 10), "empty_group"),
    ((100, -1, 100, 10), "negative"),
    ((100.5, 10, 100, 10), "not_integer"),
])
def test_input_validation(args, code):
    with pytest.raises(ABInputError) as info:
        evaluate_ab_test(*args)
    assert info.value.code == code


def test_alpha_validation():
    with pytest.raises(ABInputError):
        evaluate_ab_test(100, 10, 100, 12, alpha=0.7)


def test_sample_size_known_value():
    # Classic textbook case: 10% -> 12%, alpha 0.05 two-sided, power 0.8 -> 3,841 per group.
    assert required_sample_size(0.10, 0.02) == 3841
    assert required_sample_size(0.10, 0.20, relative=True) == 3841
    assert required_sample_size(0.10, 0.02, power=0.9) > 3841
    with pytest.raises(ABInputError):
        required_sample_size(0.10, 0.0)
    with pytest.raises(ABInputError):
        required_sample_size(0.95, 0.10)


def test_sample_ratio_mismatch():
    assert sample_ratio_mismatch(5000, 5000) == pytest.approx(1.0)
    assert sample_ratio_mismatch(5000, 5600) < 0.001


def test_experiment_from_funnel(hand_events):
    result = run_funnel(hand_events, FunnelConfig(tuple(ECOMMERCE)))
    data = experiment_from_funnel(result, hand_events).table.set_index("group")
    assert data.loc["A", "entered"] == 4 and data.loc["A", "converted"] == 2
    assert data.loc["B", "entered"] == 5 and data.loc["B", "converted"] == 1
    checkout = experiment_from_funnel(result, hand_events, target_step=4).table.set_index("group")
    assert checkout.loc["B", "converted"] == 1


def test_planted_experiment_effect_on_demo(demo_ecommerce):
    events, _ = demo_ecommerce
    result = run_funnel(events, FunnelConfig(tuple(ECOMMERCE), window=__import__("pandas").Timedelta(days=7)))
    table = experiment_from_funnel(result, events, target_step=4).table.set_index("group")
    res = evaluate_ab_test(int(table.loc["A", "entered"]), int(table.loc["A", "converted"]),
                           int(table.loc["B", "entered"]), int(table.loc["B", "converted"]))
    assert res.absolute_difference > 0 and res.significant  # B improves add_to_cart -> checkout
