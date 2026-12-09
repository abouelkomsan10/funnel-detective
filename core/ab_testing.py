"""A/B test evaluation for conversion rates.

Methods
-------
* Conversion rates with Wilson 1−α confidence intervals.
* Difference B − A with an unpooled (Wald) 1−α confidence interval.
* Two-sided pooled two-proportion z-test when every expected cell count in the
  2×2 table is at least 5; otherwise Fisher's exact test (two-sided).
* Sample-size estimate per group for a two-sided test (normal approximation).
* Sample-ratio-mismatch (SRM) check: chi-square goodness-of-fit against the
  expected split.

Statistical significance says the observed difference is unlikely under "no
difference"; it does not say the difference is large enough to matter for the
business, and it only supports a causal reading when users were randomly
assigned and the experiment was run correctly.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import pandas as pd
from scipy import stats

from core.formatting import safe_div
from core.stats_utils import two_proportion_ztest, wilson_interval

METHOD_ZTEST = "z_test"
METHOD_FISHER = "fisher_exact"


class ABInputError(ValueError):
    """Raised for invalid A/B test inputs. ``code`` is a translation key suffix."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass
class ABTestResult:
    n_a: int
    x_a: int
    n_b: int
    x_b: int
    alpha: float
    rate_a: float
    rate_b: float
    ci_a: tuple[float, float]
    ci_b: tuple[float, float]
    absolute_difference: float
    relative_improvement: float
    diff_ci: tuple[float, float]
    method: str
    statistic: float
    p_value: float
    significant: bool
    warnings: list[str] = field(default_factory=list)


def validate_inputs(n_a: int, x_a: int, n_b: int, x_b: int, alpha: float) -> None:
    for name, value in (("n_a", n_a), ("x_a", x_a), ("n_b", n_b), ("x_b", x_b)):
        if value is None or isinstance(value, bool) or not float(value).is_integer():
            raise ABInputError("not_integer", f"{name} must be a whole number.")
        if value < 0:
            raise ABInputError("negative", f"{name} cannot be negative.")
    if n_a == 0 or n_b == 0:
        raise ABInputError("empty_group", "Each group needs at least one user.")
    if x_a > n_a or x_b > n_b:
        raise ABInputError("conversions_exceed_users", "Conversions cannot exceed the number of users.")
    if not 0 < alpha < 0.5:
        raise ABInputError("bad_alpha", "The significance level must be between 0 and 0.5.")


def evaluate_ab_test(n_a: int, x_a: int, n_b: int, x_b: int, alpha: float = 0.05,
                     method: str = "auto") -> ABTestResult:
    """Compare conversion of control (A) and variant (B)."""
    validate_inputs(n_a, x_a, n_b, x_b, alpha)
    n_a, x_a, n_b, x_b = int(n_a), int(x_a), int(n_b), int(x_b)
    rate_a, rate_b = x_a / n_a, x_b / n_b
    diff = rate_b - rate_a

    # Expected counts under the null hypothesis decide which test is appropriate.
    pooled = (x_a + x_b) / (n_a + n_b)
    expected = [n_a * pooled, n_a * (1 - pooled), n_b * pooled, n_b * (1 - pooled)]
    use_fisher = method == METHOD_FISHER or (method == "auto" and min(expected) < 5)

    warnings: list[str] = []
    if use_fisher:
        statistic, p_value = stats.fisher_exact([[x_b, n_b - x_b], [x_a, n_a - x_a]], alternative="two-sided")
        statistic, p_value, used = float(statistic), float(p_value), METHOD_FISHER
        if method == "auto":
            warnings.append("small_expected_counts")
    else:
        statistic, p_value = two_proportion_ztest(x_b, n_b, x_a, n_a)
        used = METHOD_ZTEST
        if math.isnan(p_value):
            # Both groups at 0% or 100%: z-test undefined; Fisher handles it.
            statistic, p_value = stats.fisher_exact([[x_b, n_b - x_b], [x_a, n_a - x_a]])
            statistic, p_value, used = float(statistic), float(p_value), METHOD_FISHER

    z = stats.norm.ppf(1 - alpha / 2)
    se_diff = math.sqrt(rate_a * (1 - rate_a) / n_a + rate_b * (1 - rate_b) / n_b)
    diff_ci = (diff - z * se_diff, diff + z * se_diff)

    if min(n_a, n_b) < 100:
        warnings.append("small_sample")
    if x_a + x_b < 20:
        warnings.append("few_conversions")

    return ABTestResult(
        n_a=n_a, x_a=x_a, n_b=n_b, x_b=x_b, alpha=alpha,
        rate_a=rate_a, rate_b=rate_b,
        ci_a=wilson_interval(x_a, n_a, alpha), ci_b=wilson_interval(x_b, n_b, alpha),
        absolute_difference=diff, relative_improvement=safe_div(diff, rate_a),
        diff_ci=diff_ci, method=used, statistic=float(statistic), p_value=float(p_value),
        significant=bool(p_value < alpha), warnings=warnings,
    )


def required_sample_size(baseline_rate: float, minimum_detectable_effect: float, alpha: float = 0.05,
                         power: float = 0.8, relative: bool = False) -> int:
    """Users needed **per group** to detect the effect with a two-sided test.

    ``minimum_detectable_effect`` is absolute (0.02 = +2 percentage points)
    unless ``relative=True`` (0.10 = +10% of the baseline rate).

    n = (z_{1-α/2}·√(2·p̄(1−p̄)) + z_{power}·√(p1(1−p1) + p2(1−p2)))² / (p2 − p1)²
    """
    if not 0 < baseline_rate < 1:
        raise ABInputError("bad_baseline", "The baseline rate must be between 0 and 1 (exclusive).")
    if not 0 < alpha < 0.5 or not 0.5 <= power < 1:
        raise ABInputError("bad_alpha", "Alpha must be in (0, 0.5) and power in [0.5, 1).")
    p1 = baseline_rate
    p2 = p1 * (1 + minimum_detectable_effect) if relative else p1 + minimum_detectable_effect
    if not 0 < p2 < 1 or p2 == p1:
        raise ABInputError("bad_effect", "The expected variant rate must differ from the baseline and stay within (0, 1).")
    z_alpha = stats.norm.ppf(1 - alpha / 2)
    z_beta = stats.norm.ppf(power)
    p_bar = (p1 + p2) / 2
    numerator = (z_alpha * math.sqrt(2 * p_bar * (1 - p_bar)) + z_beta * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2
    return int(math.ceil(numerator / (p2 - p1) ** 2))


def sample_ratio_mismatch(n_a: int, n_b: int, expected_share_a: float = 0.5) -> float:
    """p-value of a chi-square test that the observed split matches the expected one."""
    total = n_a + n_b
    if total == 0:
        return float("nan")
    expected = [total * expected_share_a, total * (1 - expected_share_a)]
    return float(stats.chisquare([n_a, n_b], f_exp=expected).pvalue)


@dataclass
class ExperimentData:
    groups: list[str]
    table: pd.DataFrame  # group, entered, converted, conversion_rate
    users_in_multiple_groups: int
    excluded_entities: int


def experiment_from_funnel(result, events: pd.DataFrame, target_step: int | None = None) -> ExperimentData:
    """Build an A/B table from funnel results and the ``experiment_group`` column.

    Eligible users are funnel entities that entered stage 1; a conversion means
    reaching ``target_step`` (default: the last stage). Users observed in more
    than one experiment group are excluded because their exposure is ambiguous.
    """
    if "experiment_group" not in events.columns:
        raise ABInputError("no_group_column", "The dataset has no experiment_group column.")
    k = len(result.config.stages)
    target = target_step or k
    groups_per_user = events.dropna(subset=["experiment_group"]).groupby("user_id")["experiment_group"].nunique()
    ambiguous = set(groups_per_user[groups_per_user > 1].index)
    first_group = (events.dropna(subset=["experiment_group"])
                   .groupby("user_id")["experiment_group"].first())

    entities = result.entities
    groups = entities["user_id"].map(first_group)
    keep = groups.notna() & ~entities["user_id"].isin(ambiguous)
    data = entities[keep].assign(group=groups[keep].astype(str))
    table = data.groupby("group").agg(entered=("entity_id", "size"),
                                      converted=("reached", lambda r: int((r >= target).sum()))).reset_index()
    table["conversion_rate"] = table["converted"] / table["entered"]
    return ExperimentData(groups=table["group"].tolist(), table=table,
                          users_in_multiple_groups=len(ambiguous), excluded_entities=int((~keep).sum()))
