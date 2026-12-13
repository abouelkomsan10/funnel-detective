"""Cohort retention analysis."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components import charts
from components.state import export_name, filter_state, filtered_events, get_dataset, tr
from components.ui import kpi_card, page_header, require_dataset, synthetic_notice
from core.formatting import fmt_int, fmt_pct
from core.reporting import to_safe_csv
from core.retention import (RETENTION_DAYS, cohort_sizes, retention_curve, retention_summary, returning_user_trend,
                            weekly_cohort_matrix)


@st.cache_data(show_spinner=False, ttl="1h", max_entries=16)
def _compute(_events: pd.DataFrame, key: tuple, activity: tuple, mode: str, max_weeks: int):
    act = list(activity) or None
    return (retention_summary(_events, act, mode), retention_curve(_events, act, 30, mode),
            weekly_cohort_matrix(_events, act, max_weeks), cohort_sizes(_events, act),
            returning_user_trend(_events, act))


page_header("ret.title", "ret.subtitle", get_dataset())
dataset = require_dataset()
if dataset is None:
    st.stop()
synthetic_notice(dataset)
events = filtered_events(dataset)
if events.empty:
    st.warning(tr("empty.filtered"))
    st.stop()

with st.container(border=True):
    c = st.columns([3, 2, 1.2])
    event_names = events["event_name"].value_counts().index.tolist()
    activity = c[0].multiselect(tr("ret.activity"), event_names, key=f"ret_activity_{dataset.key}", placeholder=tr("ret.any_event"),
                                help=tr("ret.activity_help"))
    mode = c[1].radio(tr("ret.mode"), ["exact", "rolling"], format_func=lambda m: tr(f"ret.mode.{m}"),
                      horizontal=True, key="ret_mode", help=tr("ret.mode_help"))
    max_weeks = c[2].number_input(tr("ret.max_weeks"), min_value=2, max_value=26, value=8, key="ret_weeks")

with st.spinner(tr("common.calculating")):
    summary, curve, (rates, retained, eligible), sizes, returning = _compute(
        events, (dataset.key, filter_state(dataset)), tuple(activity), mode, int(max_weeks))

if summary.empty:
    st.info(tr("ret.no_activity"))
    st.stop()

cols = st.columns(len(RETENTION_DAYS))
for col, (_, row) in zip(cols, summary.iterrows()):
    kpi_card(col, tr("ret.day_n", n=int(row["day"])), fmt_pct(row["rate"]), tr(f"ret.def.{mode}", n=int(row["day"])),
             tr("ret.eligible_caption", retained=fmt_int(row["retained"]), eligible=fmt_int(row["eligible"])))

left, right = st.columns([7, 5])
with left:
    with st.container(border=True):
        st.subheader(tr("ret.heatmap"))
        if rates.empty:
            st.info(tr("ret.no_activity"))
        else:
            st.plotly_chart(charts.cohort_heatmap(rates, sizes, tr("ret.week")), width="stretch")
            st.caption(tr("ret.heatmap_caption"))
with right:
    with st.container(border=True):
        st.subheader(tr("ret.curve"))
        st.plotly_chart(charts.retention_curve_chart(curve, tr(f"ret.mode.{mode}")), width="stretch")
        st.caption(tr("ret.curve_caption"))

with st.container(border=True):
    st.subheader(tr("ret.returning_trend"))
    st.plotly_chart(charts.returning_trend_chart(returning, tr("ret.new_active"), tr("ret.returning_active"),
                                                 tr("ret.returning_share")), width="stretch")
    st.caption(tr("ret.returning_caption"))

with st.expander(tr("ret.tables")):
    st.dataframe(summary.assign(rate=summary["rate"].map(fmt_pct)), hide_index=True, width="stretch")
    if not rates.empty:
        matrix = rates.copy()
        matrix.index = [f"{d:%Y-%m-%d}" for d in matrix.index]
        st.dataframe(matrix.map(lambda v: fmt_pct(v)), width="stretch")
        export = rates.reset_index().melt(id_vars="cohort_week", var_name="week", value_name="retention_rate")
        export["eligible"] = eligible.reset_index().melt(id_vars="cohort_week")["value"].values
        export["retained"] = retained.reset_index().melt(id_vars="cohort_week")["value"].values
        st.download_button(tr("common.download_csv"), to_safe_csv(export), export_name(dataset, "weekly_cohort_retention.csv"), "text/csv",
                           icon=":material/download:")

with st.expander(tr("ret.definitions_title")):
    st.markdown(tr("ret.definitions_text"))
