"""Formatting helpers that render undefined values as unavailable instead of
misleading numbers."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

UNAVAILABLE = "—"


def is_missing(value: object) -> bool:
    """Return True for None, NaN, NaT and pandas NA."""
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def safe_div(numerator: float, denominator: float) -> float:
    """Divide, returning NaN instead of raising or producing inf for a zero denominator."""
    if denominator is None or is_missing(denominator) or denominator == 0:
        return float("nan")
    return float(numerator) / float(denominator)


def fmt_pct(value: float | None, digits: int = 1) -> str:
    """Format a ratio (0.25) as a percentage string ("25.0%")."""
    if is_missing(value) or (isinstance(value, float) and math.isinf(value)):
        return UNAVAILABLE
    return f"{value * 100:.{digits}f}%"


def fmt_pp(value: float | None, digits: int = 1) -> str:
    """Format a difference of two ratios as signed percentage points."""
    if is_missing(value):
        return UNAVAILABLE
    return f"{value * 100:+.{digits}f} pp"


def fmt_int(value: float | int | None) -> str:
    """Format an integer with thousands separators."""
    if is_missing(value):
        return UNAVAILABLE
    return f"{int(value):,}"


def fmt_num(value: float | None, digits: int = 2) -> str:
    if is_missing(value):
        return UNAVAILABLE
    return f"{value:,.{digits}f}"


def fmt_pvalue(value: float | None) -> str:
    if is_missing(value):
        return UNAVAILABLE
    if value < 0.0001:
        return "< 0.0001"
    return f"{value:.4f}"


def fmt_duration(seconds: float | None) -> str:
    """Render a duration in seconds as a compact human string (e.g. '2h 05m')."""
    if is_missing(seconds):
        return UNAVAILABLE
    seconds = float(seconds)
    if seconds < 0:
        return UNAVAILABLE
    if seconds < 60:
        return f"{seconds:.0f}s"
    minutes = seconds / 60
    if minutes < 60:
        whole = int(minutes)
        return f"{whole}m {int(round(seconds - whole * 60)):02d}s"
    hours = minutes / 60
    if hours < 48:
        whole = int(hours)
        return f"{whole}h {int(round(minutes - whole * 60)):02d}m"
    days = hours / 24
    return f"{days:.1f}d"


def to_python(value: object) -> object:
    """Convert numpy scalars to plain Python objects (useful for JSON/HTML)."""
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    return value
