"""Shared layout pieces: CSS, page header, sidebar, empty states, insight cards."""

from __future__ import annotations

from html import escape
from pathlib import Path

import streamlit as st

from components.state import (DEMO_SOURCES, FILTER_DIMENSIONS, SOURCE_UPLOAD, Dataset, date_bounds, filter_key,
                              get_dataset, lang, reset_filters, set_source, tr)
from core.formatting import fmt_int
from core.i18n import SUPPORTED_LANGUAGES
from core.insights import Insight

ASSETS = Path(__file__).resolve().parent.parent / "assets"

CSS = """
<style>
.block-container {padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1400px;}
[data-testid="stMetric"] {background: var(--secondary-background-color, rgba(99,102,241,0.04));}
[data-testid="stMetricLabel"] p {font-size: 0.82rem; opacity: 0.8;}
[data-testid="stMetricValue"] {font-size: 1.6rem; font-weight: 650;}
.fd-header h1 {font-size: 1.85rem; margin: 0 0 0.1rem 0; font-weight: 700; letter-spacing: -0.01em;}
.fd-header p {margin: 0; opacity: 0.72; font-size: 0.98rem;}
.fd-pill {display:inline-block; padding: 2px 10px; border-radius: 999px; font-size: 0.75rem; font-weight: 600;
          margin-right: 6px; vertical-align: middle;}
/* Solid pills with white text keep >= 4.5:1 contrast in both light and dark themes. */
.fd-pill {color: #FFFFFF;}
.fd-pill.synthetic {background: #B45309;}
.fd-pill.uploaded {background: #0369A1;}
.fd-pill.high {background: #B91C1C;}
.fd-pill.medium {background: #B45309;}
.fd-pill.low {background: #047857;}
.fd-pill.cat {background: #4F46E5;}
.fd-source {font-size: 0.82rem; line-height: 1.35;}
.fd-source b {font-size: 0.9rem;}
.fd-muted {opacity: 0.7; font-size: 0.85rem;}
.fd-bottleneck {border-left: 4px solid #EF4444; padding: 0.6rem 0.9rem; border-radius: 6px;
                background: rgba(239,68,68,0.07); margin-bottom: 0.6rem;}
.fd-bottleneck.warn {border-left-color: #F59E0B; background: rgba(245,158,11,0.07);}
.fd-bottleneck.info {border-left-color: #6366F1; background: rgba(99,102,241,0.07);}
.fd-bottleneck .t {font-weight: 650; font-size: 0.95rem;}
.fd-bottleneck .d {font-size: 0.88rem; opacity: 0.85;}
/* Phones: keep each funnel-stage row (number, event, up, down, remove) on one line. */
@media (max-width: 640px) {
  [class*="st-key-stagerow"] [data-testid="stHorizontalBlock"] {flex-wrap: nowrap !important; gap: 0.35rem;}
  [class*="st-key-stagerow"] [data-testid="stColumn"] {min-width: 0 !important;}
  [class*="st-key-stagerow"] [data-testid="stColumn"]:nth-child(n+3) {flex: 0 0 2.4rem !important;}
  [class*="st-key-stagerow"] button {padding-left: 0 !important; padding-right: 0 !important; min-width: 2.4rem;}
}
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def page_header(title_key: str, subtitle_key: str, dataset: Dataset | None = None) -> None:
    pill = ""
    if dataset is not None:
        cls, label = ("synthetic", tr("badge.synthetic")) if dataset.is_synthetic else ("uploaded", tr("badge.uploaded"))
        pill = f"<span class='fd-pill {cls}'>{label}</span>"
    st.markdown(f"<div class='fd-header'><h1>{tr(title_key)}</h1><p>{pill}{tr(subtitle_key)}</p></div>",
                unsafe_allow_html=True)
    st.write("")


def synthetic_notice(dataset: Dataset) -> None:
    if dataset.is_synthetic:
        st.caption("⚠️ " + tr("notice.synthetic"))


def no_data_state() -> None:
    st.info(tr("empty.no_upload"))
    st.page_link("app_pages/data_upload.py", label=tr("empty.go_upload"), icon=":material/upload_file:")


def no_funnel_state() -> None:
    st.info(tr("empty.no_funnel"))
    st.page_link("app_pages/funnel.py", label=tr("empty.go_funnel"), icon=":material/filter_alt:")


def require_dataset() -> Dataset | None:
    dataset = get_dataset()
    if dataset is None:
        no_data_state()
        return None
    if dataset.events.empty:
        st.warning(tr("empty.no_valid_rows"))
        return None
    return dataset


def kpi_card(container, label: str, value: str, help_text: str | None = None, caption: str | None = None) -> None:
    """A bordered metric card with an optional caption line underneath."""
    with container.container(border=True):
        st.metric(label, value, help=help_text)
        if caption:
            st.caption(caption)


def bottleneck_box(title: str, detail: str, kind: str = "") -> None:
    # Titles and details contain event names from user data, so they are escaped.
    st.markdown(f"<div class='fd-bottleneck {kind}'><div class='t'>{escape(title)}</div>"
                f"<div class='d'>{escape(detail)}</div></div>",
                unsafe_allow_html=True)


def render_insight(ins: Insight, expanded: bool = False) -> None:
    header = f"{'🔴' if ins.priority == 'high' else '🟠' if ins.priority == 'medium' else '🟢'} {ins.title}"
    with st.expander(header, expanded=expanded):
        st.markdown(
            f"<span class='fd-pill {ins.priority}'>{tr('insights.priority')}: {tr('priority.' + ins.priority)}</span>"
            f"<span class='fd-pill cat'>{escape(ins.category)}</span>"
            f"<span class='fd-muted'>{tr('insights.affected')}: {escape(ins.affected)}</span>",
            unsafe_allow_html=True)
        st.markdown(f"**{tr('insights.evidence')}.** {ins.evidence}")
        if ins.metrics:
            cols = st.columns(min(len(ins.metrics), 6))
            for col, (label, value) in zip(cols, ins.metrics.items()):
                col.metric(label, value)
        left, right = st.columns(2)
        if ins.possible_explanations:
            left.markdown(f"**{tr('insights.explanations')}** · _{tr('insights.hypotheses_note')}_")
            left.markdown("\n".join(f"- {x}" for x in ins.possible_explanations))
        if ins.investigation:
            right.markdown(f"**{tr('insights.investigation')}**")
            right.markdown("\n".join(f"- {x}" for x in ins.investigation))
        st.caption(f"**{tr('insights.limitations')}:** {ins.limitations}")


# ----------------------------------------------------------------------------- sidebar

def _on_language_change() -> None:
    st.session_state["lang"] = st.session_state["_lang_select"]


def _on_source_change(widget_key: str) -> None:
    set_source(st.session_state[widget_key])


def source_selector(widget_key: str, horizontal: bool = False) -> None:
    """Data-source picker. Several pickers stay in sync through session state."""
    st.session_state[widget_key] = st.session_state["source"]
    options = list(DEMO_SOURCES) + [SOURCE_UPLOAD]
    if horizontal:
        st.radio(tr("sidebar.data_source"), options, format_func=lambda s: tr(f"source.{s}"), key=widget_key,
                 horizontal=True, on_change=_on_source_change, args=(widget_key,))
    else:
        st.selectbox(tr("sidebar.data_source"), options, format_func=lambda s: tr(f"source.{s}"), key=widget_key,
                     on_change=_on_source_change, args=(widget_key,))


def render_sidebar() -> None:
    with st.sidebar:
        st.session_state["_lang_select"] = lang()
        st.selectbox("🌐 " + tr("sidebar.language"), list(SUPPORTED_LANGUAGES),
                     format_func=SUPPORTED_LANGUAGES.get, key="_lang_select", on_change=_on_language_change)
        source_selector("_source_select")

        dataset = get_dataset()
        if dataset is None:
            st.markdown(f"<div class='fd-source'>⚪ {tr('sidebar.no_upload')}</div>", unsafe_allow_html=True)
            return
        badge = tr("badge.synthetic") if dataset.is_synthetic else tr("badge.uploaded")
        dot = "🟠" if dataset.is_synthetic else "🔵"
        ev = dataset.events
        st.markdown(
            f"<div class='fd-source'>{dot} <b>{escape(dataset.name)}</b><br>{badge} · "
            f"{fmt_int(ev['user_id'].nunique())} {tr('word.users')} · {fmt_int(len(ev))} {tr('word.events')}</div>",
            unsafe_allow_html=True)

        bounds = date_bounds(dataset)
        if bounds is None:
            return
        st.divider()
        st.markdown(f"**{tr('sidebar.filters')}**")
        st.date_input(tr("filters.date_range"), value=bounds, min_value=bounds[0], max_value=bounds[1],
                      key=filter_key("dates", dataset), format="YYYY-MM-DD")
        for dim in FILTER_DIMENSIONS:
            if dim in ev.columns and ev[dim].notna().any():
                values = sorted(ev[dim].dropna().unique().tolist())
                st.multiselect(tr(f"dim.{dim}"), values, key=filter_key(dim, dataset), placeholder=tr("filters.all"))
        st.button(tr("filters.reset"), icon=":material/restart_alt:", width="stretch", on_click=reset_filters)
        st.caption(tr("sidebar.privacy"))
