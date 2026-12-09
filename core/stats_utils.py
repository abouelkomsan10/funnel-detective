"""Small statistical helpers shared by segmentation, bottleneck and A/B modules."""

from __future__ import annotations

import math

import numpy as np
from scipy import stats


def wilson_interval(successes: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """Wilson score confidence interval for a proportion (NaN when n == 0)."""
    if n <= 0:
        return float("nan"), float("nan")
    z = stats.norm.ppf(1 - alpha / 2)
    p = successes / n
    denom = 1 + z ** 2 / n
    centre = (p + z ** 2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z ** 2 / (4 * n ** 2)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def two_proportion_ztest(x1: int, n1: int, x2: int, n2: int) -> tuple[float, float]:
    """Pooled two-sided two-proportion z-test. Returns ``(z, p_value)``.

    Returns NaN values when the test is undefined (empty group or pooled rate of
    exactly 0 or 1).
    """
    if n1 <= 0 or n2 <= 0:
        return float("nan"), float("nan")
    p_pool = (x1 + x2) / (n1 + n2)
    se = math.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n2))
    if se == 0:
        return float("nan"), float("nan")
    z = (x1 / n1 - x2 / n2) / se
    p_value = 2 * stats.norm.sf(abs(z))
    return float(z), float(p_value)


def holm_adjust(p_values: list[float]) -> list[float]:
    """Holm–Bonferroni adjusted p-values (NaN inputs stay NaN)."""
    indexed = [(p, i) for i, p in enumerate(p_values) if not (p is None or np.isnan(p))]
    m = len(indexed)
    adjusted = [float("nan")] * len(p_values)
    running_max = 0.0
    for rank, (p, i) in enumerate(sorted(indexed)):
        value = min(1.0, (m - rank) * p)
        running_max = max(running_max, value)
        adjusted[i] = running_max
    return adjusted
