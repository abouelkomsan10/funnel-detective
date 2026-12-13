"""Session state, data-source management, filters and cached computations.

Analytical work is delegated to ``core``; this module only decides *which*
data and settings are active and caches the results per configuration.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date

import pandas as pd
import streamlit as st

from core.bottlenecks import BottleneckReport, detect_bottlenecks
from core.data_loader import SAMPLE_DIR, apply_column_mapping, load_event_file, suggest_column_mapping
from core.demo_data import generate_ecommerce_demo, generate_education_demo
from core.funnel_engine import ENTITY_SESSION, ENTITY_USER, FUNNEL_TEMPLATES, FunnelConfig, FunnelResult, run_funnel
from core.i18n import DEFAULT_LANGUAGE, t
from core.validation import ValidationReport, validate_and_clean

SOURCE_DEMO_ECOMMERCE = "demo_ecommerce"
SOURCE_DEMO_EDUCATION = "demo_education"
SOURCE_UPLOAD = "upload"

DEMO_SOURCES = {
    SOURCE_DEMO_ECOMMERCE: ("demo_ecommerce.csv", generate_ecommerce_demo, "ecommerce", 7),
    SOURCE_DEMO_EDUCATION: ("demo_education.csv", generate_education_demo, "education", 14),
}

WINDOW_UNITS = {"minutes": "min", "hours": "h", "days": "D"}


@dataclass
class Dataset:
    key: str  # cache key: changes whenever the underlying data changes
    source: str
    name: str
    events: pd.DataFrame
    report: ValidationReport
    is_synthetic: bool


# ----------------------------------------------------------------------------- language

def lang() -> str:
    return st.session_state.get("lang", DEFAULT_LANGUAGE)


def tr(key: str, **params: object) -> str:
    """Translate ``key`` into the active UI language."""
    return t(key, lang(), **params)


def _copy_widget_value(widget_key: str, target_key: str) -> None:
    st.session_state[target_key] = st.session_state[widget_key]


def persistent_widget(widget, label: str, key: str, **kwargs):
    """Render ``widget`` bound to a session key that survives page changes.

    Streamlit removes the state of widgets that are not rendered on the current
    page, so the widget uses a shadow key and copies its value into ``key``.
    """
    widget_key = f"_w_{key}"
    st.session_state[widget_key] = st.session_state[key]
    return widget(label, key=widget_key, on_change=_copy_widget_value, args=(widget_key, key), **kwargs)


# ----------------------------------------------------------------------------- init

def init_state() -> None:
    ss = st.session_state
    ss.setdefault("lang", DEFAULT_LANGUAGE)
    ss.setdefault("source", SOURCE_DEMO_ECOMMERCE)
    ss.setdefault("upload", None)
    ss.setdefault("stage_seq", 0)
    ss.setdefault("ab_report", None)
    if "funnel_stages" not in ss:
        reset_funnel_for_source(ss["source"])


def _new_stage(event: str) -> dict:
    st.session_state["stage_seq"] += 1
    return {"id": st.session_state["stage_seq"], "event": event}


def set_funnel_stages(events: list[str]) -> None:
    st.session_state["funnel_stages"] = [_new_stage(e) for e in events]


def reset_funnel_for_source(source: str) -> None:
    """Default funnel and window for a data source; clears filters."""
    ss = st.session_state
    if source in DEMO_SOURCES:
        _, _, template, window_days = DEMO_SOURCES[source]
        set_funnel_stages(FUNNEL_TEMPLATES[template])
        ss["window_enabled"], ss["window_value"], ss["window_unit"] = True, window_days, "days"
    else:
        ss["funnel_stages"] = []
        ss["window_enabled"], ss["window_value"], ss["window_unit"] = True, 7, "days"
    ss["entity"] = ENTITY_USER
    ss.pop("ab_report", None)
    ss.pop("report_html", None)


def set_source(source: str) -> None:
    if st.session_state.get("source") != source:
        st.session_state["source"] = source
        reset_funnel_for_source(source)
        if source == SOURCE_UPLOAD:
            upload = st.session_state.get("upload")
            if upload and upload.get("events") is not None:
                suggest_upload_funnel(upload["events"])


def suggest_upload_funnel(events: pd.DataFrame) -> None:
    """Pick a matching template for uploaded data, else the most frequent events."""
    names = set(events["event_name"].unique())
    for template in ("ecommerce", "education", "saas"):
        if set(FUNNEL_TEMPLATES[template]) <= names:
            set_funnel_stages(FUNNEL_TEMPLATES[template])
            return
    top = events["event_name"].value_counts().index.tolist()[:3]
    set_funnel_stages(top if len(top) >= 2 else [])


# ----------------------------------------------------------------------------- data

@st.cache_data(show_spinner=False)
def _load_demo(source: str) -> tuple[pd.DataFrame, ValidationReport]:
    filename, generator, _, _ = DEMO_SOURCES[source]
    path = SAMPLE_DIR / filename
    if path.exists():
        raw = load_event_file(path)
    else:  # regenerate if the sample file was deleted
        raw = generator()
        raw["timestamp"] = raw["timestamp"].astype(str)
    mapped = apply_column_mapping(raw, suggest_column_mapping(list(raw.columns)))
    return validate_and_clean(mapped)


def hash_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()[:16]


def get_dataset() -> Dataset | None:
    """The currently active dataset, or None when an upload is selected but missing."""
    source = st.session_state["source"]
    if source in DEMO_SOURCES:
        events, report = _load_demo(source)
        return Dataset(key=source, source=source, name=tr(f"source.{source}"), events=events, report=report,
                       is_synthetic=True)
    upload = st.session_state.get("upload")
    if not upload or upload.get("events") is None:
        return None
    return Dataset(key=f"upload-{upload['hash']}-{upload['mapping_hash']}", source=source, name=upload["name"],
                   events=upload["events"], report=upload["report"], is_synthetic=False)


def export_name(dataset: Dataset, filename: str) -> str:
    """File name for a download; exports of demo data are marked as synthetic."""
    return f"SYNTHETIC_demo_{filename}" if dataset.is_synthetic else filename


# ----------------------------------------------------------------------------- filters

FILTER_DIMENSIONS = ("device_type", "traffic_source", "country")


def filter_key(name: str, dataset: Dataset) -> str:
    """Widget key of a sidebar filter.

    The key includes the dataset key: the browser re-sends a widget's last
    value on every rerun, so a filter from one dataset (e.g. its date range)
    would otherwise leak into the next dataset.
    """
    return f"flt_{name}_{dataset.key}_{st.session_state.get('filter_generation', 0)}"


def filter_state(dataset: Dataset) -> tuple:
    """Hashable description of the active filters."""
    ss = st.session_state
    dates = ss.get(filter_key("dates", dataset))
    date_part = tuple(str(d) for d in dates) if isinstance(dates, (tuple, list)) and len(dates) == 2 else ()
    dims = tuple((d, tuple(sorted(ss.get(filter_key(d, dataset), []) or []))) for d in FILTER_DIMENSIONS
                 if d in dataset.events.columns)
    return date_part, dims


def reset_filters() -> None:
    """Reset all filters by moving to a new generation of widget keys."""
    st.session_state["filter_generation"] = st.session_state.get("filter_generation", 0) + 1


# Caches that can hold uploaded data expire after one hour (ttl="1h"), so results derived
# from a visitor's file do not stay in the server's memory indefinitely.
@st.cache_data(show_spinner=False, ttl="1h", max_entries=16)
def _filter_events(_events: pd.DataFrame, dataset_key: str, state: tuple) -> pd.DataFrame:
    date_part, dims = state
    events = _events
    if date_part:
        start, end = pd.Timestamp(date_part[0]), pd.Timestamp(date_part[1]) + pd.Timedelta(days=1)
        events = events[(events["timestamp"] >= start) & (events["timestamp"] < end)]
    for dim, values in dims:
        if values:
            events = events[events[dim].isin(values)]
    return events.reset_index(drop=True)


def filtered_events(dataset: Dataset) -> pd.DataFrame:
    return _filter_events(dataset.events, dataset.key, filter_state(dataset))


def describe_filters(dataset: Dataset) -> tuple[str, str]:
    """Human-readable ``(date_range, other_filters)`` for reports and captions."""
    date_part, dims = filter_state(dataset)
    if date_part:
        date_range = f"{date_part[0]} – {date_part[1]}"
    else:
        ev = dataset.events
        date_range = f"{ev['timestamp'].min():%Y-%m-%d} – {ev['timestamp'].max():%Y-%m-%d}" if len(ev) else "—"
    active = [f"{tr('dim.' + d)}: {', '.join(v)}" for d, v in dims if v]
    return date_range, "; ".join(active) if active else tr("filters.none")


def date_bounds(dataset: Dataset) -> tuple[date, date] | None:
    if dataset.events.empty:
        return None
    return dataset.events["timestamp"].min().date(), dataset.events["timestamp"].max().date()


# ----------------------------------------------------------------------------- funnel

def funnel_config() -> FunnelConfig | None:
    """Build the funnel configuration from session state (None if invalid)."""
    ss = st.session_state
    stages = tuple(s["event"] for s in ss.get("funnel_stages", []) if s.get("event"))
    if len(stages) < 2:
        return None
    window = None
    if ss.get("window_enabled", True):
        value = float(ss.get("window_value", 7) or 0)
        if value <= 0:
            return None
        window = pd.Timedelta(value, unit=WINDOW_UNITS[ss.get("window_unit", "days")])
    entity = ss.get("entity", ENTITY_USER)
    return FunnelConfig(stages=stages, window=window, entity=entity)


@st.cache_data(show_spinner=False, ttl="1h", max_entries=24)
def _run_funnel(_events: pd.DataFrame, cache_key: tuple, config: FunnelConfig) -> FunnelResult:
    return run_funnel(_events, config)


@st.cache_data(show_spinner=False, ttl="1h", max_entries=24)
def _bottlenecks(_result: FunnelResult, cache_key: tuple) -> BottleneckReport:
    return detect_bottlenecks(_result)


def current_funnel(dataset: Dataset, events: pd.DataFrame) -> tuple[FunnelResult | None, BottleneckReport | None]:
    config = funnel_config()
    if config is None:
        return None, None
    if config.entity == ENTITY_SESSION and "session_id" not in events.columns:
        return None, None
    key = (dataset.key, filter_state(dataset), config)
    result = _run_funnel(events, key, config)
    return result, _bottlenecks(result, key)


def session_analysis_available(events: pd.DataFrame) -> bool:
    return "session_id" in events.columns and events["session_id"].notna().mean() >= 0.95
