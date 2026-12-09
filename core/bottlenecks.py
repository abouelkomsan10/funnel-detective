"""Bottleneck detection.

Four *different* concepts are reported separately on purpose:

* **Largest absolute loss** – the transition that loses the most entities.
  Early stages usually win here simply because more entities are present.
* **Highest drop-off rate** – the transition with the highest percentage of
  entities that do not continue. This is the classic "bottleneck".
* **Slow transitions** – transitions whose median completion time is at least
  ``slow_factor`` times the median of all transition medians.
* **Conversion change over time** – conversion in the most recent third of
  complete periods compared with the earlier periods (two-proportion z-test),
  for the whole funnel and for the highest drop-off transition.

Segment under-performance is handled in :mod:`core.segmentation`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from core.funnel_engine import FunnelResult, conversion_trend
from core.stats_utils import two_proportion_ztest


@dataclass
class TrendChange:
    first_rate: float
    second_rate: float
    first_n: int
    second_n: int
    first_period: str
    second_period: str
    p_value: float
    scope: str = ""  # "" = whole funnel, otherwise the transition label

    @property
    def change(self) -> float:
        return self.second_rate - self.first_rate


@dataclass
class BottleneckReport:
    largest_absolute_loss: dict | None = None
    highest_drop_off: dict | None = None
    slow_transitions: list[dict] = field(default_factory=list)
    trend_change: TrendChange | None = None
    transition_trend_change: TrendChange | None = None
    median_of_medians: float = float("nan")


def detect_bottlenecks(result: FunnelResult, slow_factor: float = 2.0, min_entered: int = 1) -> BottleneckReport:
    """Identify the transitions that deserve attention."""
    report = BottleneckReport()
    trans = result.transitions
    valid = trans[(trans["entered"] >= min_entered) & trans["conversion_rate"].notna()] if len(trans) else trans
    if len(valid):
        # idxmax returns the first maximum, so ties go to the earliest transition.
        report.largest_absolute_loss = valid.loc[valid["lost"].idxmax()].to_dict()
        report.highest_drop_off = valid.loc[valid["drop_off_rate"].idxmax()].to_dict()

        medians = valid["median_seconds"].dropna()
        if len(medians) >= 2:
            report.median_of_medians = float(np.median(medians))
            threshold = slow_factor * report.median_of_medians
            for _, row in valid.iterrows():
                if not np.isnan(row["median_seconds"]) and row["median_seconds"] >= threshold and threshold > 0:
                    item = row.to_dict()
                    item["ratio_to_typical"] = row["median_seconds"] / report.median_of_medians
                    report.slow_transitions.append(item)

    report.trend_change = detect_trend_change(result)
    if report.highest_drop_off is not None:
        report.transition_trend_change = detect_trend_change(
            result, from_step=int(report.highest_drop_off["from_step"]))
    return report


def detect_trend_change(result: FunnelResult, freq: str = "W", min_periods: int = 4,
                        from_step: int | None = None) -> TrendChange | None:
    """Compare recent conversion with the earlier baseline (complete periods only).

    The most recent third of complete periods (at least two) is compared with
    all earlier complete periods using a two-proportion z-test. Recent periods
    are where regressions matter most, and a recent-vs-baseline split does not
    dilute a recent change the way a first-half/second-half split would.

    With ``from_step`` the comparison covers one transition (step → step + 1),
    grouped by when entities reached ``from_step``; otherwise the whole funnel.
    """
    trend = (transition_trend(result, from_step, freq) if from_step is not None
             else conversion_trend(result, freq=freq))
    trend = trend[trend["complete"]] if len(trend) else trend
    if len(trend) < min_periods:
        return None
    recent = max(2, len(trend) // 3)
    first, second = trend.iloc[:-recent], trend.iloc[-recent:]
    x1, n1 = int(first["converted"].sum()), int(first["entered"].sum())
    x2, n2 = int(second["converted"].sum()), int(second["entered"].sum())
    if n1 == 0 or n2 == 0:
        return None
    _, p_value = two_proportion_ztest(x1, n1, x2, n2)
    fmt = "%Y-%m-%d"
    return TrendChange(
        first_rate=x1 / n1, second_rate=x2 / n2, first_n=n1, second_n=n2,
        first_period=f"{first['period'].iloc[0].strftime(fmt)} – {(first['period'].iloc[-1]).strftime(fmt)}",
        second_period=f"{second['period'].iloc[0].strftime(fmt)} – {(second['period'].iloc[-1]).strftime(fmt)}",
        p_value=p_value,
        scope="" if from_step is None else str(result.transitions.iloc[from_step - 1]["transition"]),
    )


def transition_trend(result: FunnelResult, from_step: int, freq: str = "W") -> pd.DataFrame:
    """Conversion of one transition (``from_step`` → next) per period.

    Entities are grouped by the period in which they reached ``from_step``.
    Completeness follows the same rule as :func:`conversion_trend`.
    """
    columns = ["period", "entered", "converted", "conversion_rate", "complete"]
    entities = result.entities
    if entities.empty or from_step >= len(result.config.stages):
        return pd.DataFrame(columns=columns)
    reached_from = entities[entities["reached"] >= from_step]
    stamp = reached_from[f"t{from_step - 1}"]
    if freq == "W":
        period, period_len = stamp.dt.to_period("W-SUN").dt.start_time, pd.Timedelta(days=7)
    else:
        period, period_len = stamp.dt.normalize(), pd.Timedelta(days=1)
    data = reached_from.assign(period=period, converted=(reached_from["reached"] >= from_step + 1).astype(int))
    trend = data.groupby("period").agg(entered=("entity_id", "size"), converted=("converted", "sum")).reset_index()
    trend["conversion_rate"] = trend["converted"] / trend["entered"]
    horizon = result.config.window if result.config.window is not None else pd.Timedelta(days=7)
    trend["complete"] = ((trend["period"] + period_len + horizon) <= result.data_end
                         if result.data_end is not None else False)
    return trend[columns]
