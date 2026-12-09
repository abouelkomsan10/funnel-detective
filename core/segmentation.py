"""Segment comparison of funnel results.

Segment assignment rule
-----------------------
Attributes such as device or traffic source can change between a user's events
(e.g. a user who browses on mobile and buys on desktop). To keep segments
mutually exclusive, each funnel entity is assigned the attribute value recorded
on the **event that started its funnel attempt** (stage 1). If that event has no
value, the entity is placed in the ``(missing)`` segment; values are never
guessed.

The derived ``user_type`` dimension labels an entity *returning* when the user
had any activity on an earlier calendar day than the funnel start, otherwise
*new*.

Each segment is compared with all other entities combined using a two-proportion
z-test. Because many segments are tested at once, p-values are Holm-adjusted.
Segments below ``min_sample`` entities are flagged and never reported as
significant.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from core.funnel_engine import FunnelResult, summarise_progress
from core.schema import ROW_ORDER_COLUMN, SEGMENT_COLUMNS
from core.stats_utils import holm_adjust, two_proportion_ztest, wilson_interval

USER_TYPE = "user_type"
MISSING_LABEL = "(missing)"
INSUFFICIENT_SAMPLE = 30
SMALL_SAMPLE = 100


@dataclass
class SegmentComparison:
    dimension: str
    table: pd.DataFrame  # one row per segment
    stage_counts: pd.DataFrame  # long format: segment, step, stage, entities, conversion_from_start
    transitions: pd.DataFrame  # long format: segment + transition metrics


def available_dimensions(events: pd.DataFrame) -> list[str]:
    """Segment dimensions that exist and contain at least one value."""
    dims = [c for c in SEGMENT_COLUMNS if c in events.columns and events[c].notna().any()]
    return dims + [USER_TYPE]


def assign_segments(result: FunnelResult, events: pd.DataFrame, dimension: str,
                    all_events: pd.DataFrame | None = None) -> pd.Series:
    """Return the segment label of every entity in ``result.entities``."""
    entities = result.entities
    if entities.empty:
        return pd.Series(dtype=object)
    if dimension == USER_TYPE:
        source = all_events if all_events is not None else events
        first_seen = source.groupby("user_id")["timestamp"].min().dt.normalize()
        entry_day = entities["t0"].dt.normalize()
        seen = entities["user_id"].map(first_seen)
        labels = np.where(seen < entry_day, "returning", "new")
        return pd.Series(labels, index=entities.index, dtype=object)
    if dimension not in events.columns:
        raise ValueError(f"Column '{dimension}' is not available.")
    lookup = events.set_index(ROW_ORDER_COLUMN)[dimension]
    values = entities["entry_row"].map(lookup)
    return values.astype(object).where(values.notna(), MISSING_LABEL).astype(str)


def sample_flag(n: int, min_sample: int = SMALL_SAMPLE) -> str:
    if n < INSUFFICIENT_SAMPLE:
        return "insufficient"
    if n < min_sample:
        return "small"
    return "ok"


def compare_segments(result: FunnelResult, events: pd.DataFrame, dimension: str,
                     min_sample: int = SMALL_SAMPLE, alpha: float = 0.05,
                     all_events: pd.DataFrame | None = None,
                     segments: list[str] | None = None) -> SegmentComparison:
    """Compute funnel metrics for every segment of ``dimension``."""
    stages = list(result.config.stages)
    k = len(stages)
    entities = result.entities.copy()
    entities["segment"] = assign_segments(result, events, dimension, all_events)

    total_n = len(entities)
    total_conv = int((entities["reached"] == k).sum()) if total_n else 0

    rows, stage_rows, trans_rows = [], [], []
    labels = sorted(entities["segment"].dropna().unique().tolist()) if total_n else []
    if segments:
        labels = [s for s in labels if s in set(segments)]
    for label in labels:
        part = entities[entities["segment"] == label]
        n = len(part)
        conv = int((part["reached"] == k).sum())
        rate = conv / n if n else float("nan")
        rest_n, rest_conv = total_n - n, total_conv - conv
        rest_rate = rest_conv / rest_n if rest_n else float("nan")
        _, p_value = two_proportion_ztest(conv, n, rest_conv, rest_n)
        flag = sample_flag(n, min_sample)
        if flag == "insufficient":
            p_value = float("nan")
        low, high = wilson_interval(conv, n, alpha)
        stages_df, trans_df = summarise_progress(part, stages)
        converters = part[part["reached"] == k]
        row = {
            "segment": label,
            "entities": n,
            "share": n / total_n if total_n else float("nan"),
            "converted": conv,
            "conversion_rate": rate,
            "ci_low": low,
            "ci_high": high,
            "rest_conversion_rate": rest_rate,
            "difference_vs_rest": rate - rest_rate if n and rest_n else float("nan"),
            "p_value": p_value,
            "median_time_to_convert": float(converters["time_to_convert"].median()) if len(converters) else float("nan"),
            "sample_flag": flag,
        }
        for _, tr in trans_df.iterrows():
            row[f"drop_off_{int(tr['from_step'])}"] = tr["drop_off_rate"]
        rows.append(row)
        stage_rows.append(stages_df.assign(segment=label))
        trans_rows.append(trans_df.assign(segment=label))

    table = pd.DataFrame(rows)
    if len(table):
        table["p_adjusted"] = holm_adjust(table["p_value"].tolist())
        table["significant"] = (table["p_adjusted"] < alpha) & (table["sample_flag"] == "ok")
        table = table.sort_values("entities", ascending=False).reset_index(drop=True)
    stage_counts = pd.concat(stage_rows, ignore_index=True) if stage_rows else pd.DataFrame()
    transitions = pd.concat(trans_rows, ignore_index=True) if trans_rows else pd.DataFrame()
    return SegmentComparison(dimension=dimension, table=table, stage_counts=stage_counts, transitions=transitions)


def underperforming_segments(comparison: SegmentComparison, min_relative_gap: float = 0.15) -> pd.DataFrame:
    """Segments significantly below the rest of the population by a meaningful margin."""
    table = comparison.table
    if table.empty:
        return table
    relative_gap = (table["rest_conversion_rate"] - table["conversion_rate"]) / table["rest_conversion_rate"]
    mask = table["significant"] & (table["difference_vs_rest"] < 0) & (relative_gap >= min_relative_gap)
    mask &= table["segment"] != MISSING_LABEL
    return table[mask].assign(relative_gap=relative_gap[mask])
