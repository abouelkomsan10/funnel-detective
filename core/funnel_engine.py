"""Sequential, event-based funnel analysis.

Algorithm (explained in detail in docs/ANALYTICAL_METHODOLOGY.md)
------------------------------------------------------------------
For every analysis entity (a user, or a session when session-based analysis
is selected):

1. Take the entity's events whose name is one of the funnel stages and sort
   them by ``(timestamp, _row)``. ``_row`` is the position of the event in the
   source file, so events with *identical timestamps* keep their file order.
2. Every occurrence of the first stage event is a possible *funnel start*.
   From each start, walk forward through the sorted events and greedily match
   the next required stage with the earliest following event of that name.
   An event can satisfy at most one stage, and a later stage can only be
   satisfied by an event that comes strictly after the previously matched
   event in the sorted order (same timestamp is allowed when the event appears
   later in the file).
3. If a conversion window ``W`` is set, a stage only counts when its event
   occurs within ``W`` of the start event (inclusive).
4. The entity's result is the attempt that reaches the furthest stage. Ties are
   broken by the earliest start, so results are deterministic.

Each entity is counted at most once per stage, so repeated events never
inflate conversion counts.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from core.formatting import safe_div
from core.schema import ROW_ORDER_COLUMN

ENTITY_USER = "user"
ENTITY_SESSION = "session"

FUNNEL_TEMPLATES: dict[str, list[str]] = {
    "ecommerce": ["visit", "product_view", "add_to_cart", "checkout", "purchase"],
    "saas": ["landing_page", "registration", "activation", "subscription"],
    "education": ["landing_page", "registration", "first_lesson", "lesson_completed", "return_visit"],
}


@dataclass(frozen=True)
class FunnelConfig:
    stages: tuple[str, ...]
    window: pd.Timedelta | None = None
    entity: str = ENTITY_USER

    def __post_init__(self) -> None:
        if len(self.stages) < 2:
            raise ValueError("A funnel needs at least two stages.")
        if self.entity not in (ENTITY_USER, ENTITY_SESSION):
            raise ValueError(f"Unknown entity type: {self.entity}")
        if self.window is not None and self.window <= pd.Timedelta(0):
            raise ValueError("The conversion window must be positive.")

    @property
    def key_column(self) -> str:
        return "user_id" if self.entity == ENTITY_USER else "session_id"


@dataclass
class FunnelResult:
    config: FunnelConfig
    entities: pd.DataFrame  # one row per entity that entered stage 1
    stages: pd.DataFrame  # one row per stage
    transitions: pd.DataFrame  # one row per consecutive stage pair
    data_end: pd.Timestamp | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def n_entered(self) -> int:
        return int(self.stages["entities"].iloc[0]) if len(self.stages) else 0

    @property
    def n_converted(self) -> int:
        return int(self.stages["entities"].iloc[-1]) if len(self.stages) else 0

    @property
    def overall_conversion(self) -> float:
        return safe_div(self.n_converted, self.n_entered)

    @property
    def median_time_to_convert(self) -> float:
        """Median seconds from stage 1 to the final stage among converters."""
        conv = self.entities[self.entities["reached"] == len(self.config.stages)]
        if conv.empty:
            return float("nan")
        return float(conv["time_to_convert"].median())

    @property
    def mean_time_to_convert(self) -> float:
        conv = self.entities[self.entities["reached"] == len(self.config.stages)]
        if conv.empty:
            return float("nan")
        return float(conv["time_to_convert"].mean())


def _match_entity(codes: np.ndarray, times: np.ndarray, stage_codes: np.ndarray,
                  window_ns: int | None) -> tuple[int, list[int], list[int]]:
    """Match one entity's sorted event codes against the funnel stages.

    Returns ``(reached, matched_times, matched_positions)`` for the best attempt.
    """
    k = len(stage_codes)
    n = len(codes)
    best_reached = 0
    best_times: list[int] = []
    best_pos: list[int] = []
    starts = np.flatnonzero(codes == stage_codes[0])
    for start in starts:
        matched_times = [int(times[start])]
        matched_pos = [int(start)]
        deadline = times[start] + window_ns if window_ns is not None else None
        stage = 1
        pos = start + 1
        while stage < k and pos < n:
            if deadline is not None and times[pos] > deadline:
                break
            if codes[pos] == stage_codes[stage]:
                matched_times.append(int(times[pos]))
                matched_pos.append(int(pos))
                stage += 1
            pos += 1
        if stage > best_reached:
            best_reached, best_times, best_pos = stage, matched_times, matched_pos
            if stage == k:
                break
    return best_reached, best_times, best_pos


def compute_entity_progress(events: pd.DataFrame, config: FunnelConfig) -> pd.DataFrame:
    """Return one row per entity that performed the first stage.

    Columns: ``entity_id``, ``user_id``, ``reached`` (1..k), ``entry_row``
    (source row of the start event), ``t0..t{k-1}`` (timestamps of matched
    stages, NaT when not reached) and ``time_to_convert`` (seconds, NaN unless
    converted).
    """
    stages = list(config.stages)
    k = len(stages)
    key = config.key_column
    time_cols = [f"t{i}" for i in range(k)]
    empty = pd.DataFrame(columns=["entity_id", "user_id", "reached", "entry_row", *time_cols, "time_to_convert"])
    if key not in events.columns or events.empty:
        return empty

    relevant = events[events["event_name"].isin(set(stages))]
    relevant = relevant[relevant[key].notna()]
    if relevant.empty:
        return empty
    relevant = relevant.sort_values([key, "timestamp", ROW_ORDER_COLUMN], kind="mergesort")

    name_to_code = {name: i for i, name in enumerate(dict.fromkeys(stages))}
    stage_codes = np.array([name_to_code[s] for s in stages], dtype=np.int64)
    codes = relevant["event_name"].map(name_to_code).to_numpy(dtype=np.int64)
    times = relevant["timestamp"].to_numpy(dtype="datetime64[ns]").astype(np.int64)
    rows = relevant[ROW_ORDER_COLUMN].to_numpy(dtype=np.int64)
    keys = relevant[key].astype(str).to_numpy()
    users = relevant["user_id"].astype(str).to_numpy()
    window_ns = int(config.window.value) if config.window is not None else None

    boundaries = np.flatnonzero(keys[1:] != keys[:-1]) + 1
    starts = np.concatenate(([0], boundaries))
    ends = np.concatenate((boundaries, [len(keys)]))

    out_entity, out_user, out_reached, out_entry = [], [], [], []
    out_times = np.full((len(starts), k), np.iinfo(np.int64).min, dtype=np.int64)
    n_out = 0
    for s, e in zip(starts, ends):
        reached, matched_times, matched_pos = _match_entity(codes[s:e], times[s:e], stage_codes, window_ns)
        if reached == 0:
            continue
        out_entity.append(keys[s])
        out_user.append(users[s + matched_pos[0]])
        out_reached.append(reached)
        out_entry.append(int(rows[s + matched_pos[0]]))
        out_times[n_out, :reached] = matched_times
        n_out += 1

    result = pd.DataFrame({
        "entity_id": out_entity,
        "user_id": out_user,
        "reached": np.array(out_reached, dtype=np.int64),
        "entry_row": np.array(out_entry, dtype=np.int64),
    })
    for i, col in enumerate(time_cols):
        # int64 minimum is NumPy's NaT representation, so unreached stages become NaT.
        result[col] = pd.to_datetime(out_times[:n_out, i].astype("datetime64[ns]"))
    result["time_to_convert"] = (result[time_cols[-1]] - result["t0"]).dt.total_seconds()
    return result


def summarise_progress(progress: pd.DataFrame, stages: list[str] | tuple[str, ...]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Aggregate per-entity progress into stage and transition tables."""
    k = len(stages)
    reached = progress["reached"].to_numpy() if len(progress) else np.array([], dtype=np.int64)
    counts = [int((reached >= i + 1).sum()) for i in range(k)]
    first = counts[0] if counts else 0

    stage_rows = []
    for i, name in enumerate(stages):
        stage_rows.append({
            "step": i + 1,
            "stage": name,
            "entities": counts[i],
            "conversion_from_previous": safe_div(counts[i], counts[i - 1]) if i > 0 else safe_div(counts[0], counts[0]),
            "conversion_from_start": safe_div(counts[i], first),
        })
    stages_df = pd.DataFrame(stage_rows)

    trans_rows = []
    for i in range(k - 1):
        entered, converted = counts[i], counts[i + 1]
        if len(progress):
            done = progress[progress["reached"] >= i + 2]
            durations = (done[f"t{i + 1}"] - done[f"t{i}"]).dt.total_seconds()
        else:
            durations = pd.Series(dtype=float)
        conv = safe_div(converted, entered)
        trans_rows.append({
            "transition": f"{stages[i]} → {stages[i + 1]}",
            "from_stage": stages[i],
            "to_stage": stages[i + 1],
            "from_step": i + 1,
            "entered": entered,
            "converted": converted,
            "lost": entered - converted,
            "conversion_rate": conv,
            "drop_off_rate": 1 - conv if not np.isnan(conv) else float("nan"),
            "median_seconds": float(durations.median()) if len(durations) else float("nan"),
            "p75_seconds": float(durations.quantile(0.75)) if len(durations) else float("nan"),
        })
    transitions_df = pd.DataFrame(trans_rows)
    return stages_df, transitions_df


def run_funnel(events: pd.DataFrame, config: FunnelConfig) -> FunnelResult:
    """Run the full sequential funnel analysis."""
    notes: list[str] = []
    if config.entity == ENTITY_SESSION and "session_id" not in events.columns:
        raise ValueError("Session-based analysis requires a session_id column.")
    progress = compute_entity_progress(events, config)
    stages_df, transitions_df = summarise_progress(progress, config.stages)
    missing = [s for s in dict.fromkeys(config.stages) if s not in set(events["event_name"].unique())]
    if missing:
        notes.append("missing_stage_events:" + ", ".join(missing))
    data_end = events["timestamp"].max() if len(events) else None
    return FunnelResult(config=config, entities=progress, stages=stages_df, transitions=transitions_df,
                        data_end=data_end, notes=notes)


def conversion_trend(result: FunnelResult, freq: str = "W") -> pd.DataFrame:
    """Overall conversion by the period in which entities entered the funnel.

    ``freq`` is ``"D"`` (day) or ``"W"`` (week starting Monday). A period is
    flagged ``complete=False`` when entities that entered at its end have not
    yet had a full conversion window before the data ends (or 7 days when no
    window is set), because their conversion rate is still under-counted.
    """
    progress = result.entities
    k = len(result.config.stages)
    columns = ["period", "entered", "converted", "conversion_rate", "complete"]
    if progress.empty:
        return pd.DataFrame(columns=columns)
    if freq == "W":
        period = progress["t0"].dt.to_period("W-SUN").dt.start_time
        period_len = pd.Timedelta(days=7)
    else:
        period = progress["t0"].dt.normalize()
        period_len = pd.Timedelta(days=1)
    grouped = progress.assign(period=period, converted=(progress["reached"] == k).astype(int)).groupby("period")
    trend = grouped.agg(entered=("entity_id", "size"), converted=("converted", "sum")).reset_index()
    trend["conversion_rate"] = trend["converted"] / trend["entered"]
    horizon = result.config.window if result.config.window is not None else pd.Timedelta(days=7)
    if result.data_end is not None:
        trend["complete"] = (trend["period"] + period_len + horizon) <= result.data_end
    else:
        trend["complete"] = False
    return trend[columns]


def naive_event_counts(events: pd.DataFrame, stages: list[str] | tuple[str, ...]) -> pd.DataFrame:
    """Order-independent counting, used to show why naive funnels mislead.

    For every stage: total events with that name and unique users who did it
    *at any time*, with "conversion" computed as unique users relative to the
    first stage. No ordering or time window is applied.
    """
    rows = []
    first_users = None
    for i, stage in enumerate(stages):
        subset = events[events["event_name"] == stage]
        users = int(subset["user_id"].nunique())
        if i == 0:
            first_users = users
        rows.append({
            "step": i + 1,
            "stage": stage,
            "event_count": int(len(subset)),
            "unique_users": users,
            "naive_conversion_from_start": safe_div(users, first_users or 0),
        })
    return pd.DataFrame(rows)
