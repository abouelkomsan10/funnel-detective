"""Overview dashboard: headline KPIs, funnel snapshot and activity trends."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components import charts
from components.state import current_funnel, filter_state, filtered_events, get_dataset, tr
from components.ui import bottleneck_box, kpi_card, no_funnel_state, page_header, require_dataset, synthetic_notice
from core import sql_queries
from core.formatting import fmt_duration, fmt_int, fmt_pct


@st.cache_data(show_spinner=False, ttl="1h", max_entries=16)
def _kpis(_events: pd.DataFrame, key: tuple) -> tuple[dict, pd.DataFrame]:
    return sql_queries.kpi_summary(_events), sql_queries.daily_activity(_events)


page_header("overview.title", "overview.subtitle", get_dataset())
dataset = require_dataset()
if dataset is None:
    st.stop()
synthetic_notice(dataset)

events = filtered_events(dataset)
if events.empty:
    st.warning(tr("empty.filtered"))
    st.stop()

with st.spinner(tr("common.calculating")):
    kpi, daily = _kpis(events, (dataset.key, filter_state(dataset)))
    result, bottlenecks = current_funnel(dataset, events)

# --- KPI rows -----------------------------------------------------------------
c = st.columns(4)
kpi_card(c[0], tr("kpi.total_users"), fmt_int(kpi["total_users"]), tr("def.total_users"))
kpi_card(c[1], tr("kpi.total_events"), fmt_int(kpi["total_events"]), tr("def.total_events"))
kpi_card(c[2], tr("kpi.active_users"), fmt_int(kpi["active_users"]), tr("def.active_users"))
kpi_card(c[3], tr("kpi.returning_rate"), fmt_pct(kpi["returning_rate"]), tr("def.returning_rate"),
         tr("kpi.returning_caption", n=fmt_int(kpi["returning_users"])))

c = st.columns(4)
if result is not None and result.n_entered > 0:
    k = len(result.config.stages)
    kpi_card(c[0], tr("kpi.conversions"), fmt_int(result.n_converted), tr("def.conversions"),
             tr("kpi.conversions_caption", stage=result.config.stages[-1]))
    kpi_card(c[1], tr("kpi.overall_conversion"), fmt_pct(result.overall_conversion), tr("def.overall_conversion"),
             tr("kpi.of_entered", n=fmt_int(result.n_entered)))
    kpi_card(c[2], tr("kpi.avg_time"), fmt_duration(result.mean_time_to_convert), tr("def.avg_time"),
             tr("kpi.median_caption", value=fmt_duration(result.median_time_to_convert)))
    top = bottlenecks.highest_drop_off if bottlenecks else None
    kpi_card(c[3], tr("kpi.bottleneck"), fmt_pct(top["drop_off_rate"]) if top else "—", tr("def.bottleneck"),
             top["transition"] if top else None)
else:
    with c[0]:
        no_funnel_state()

st.write("")
left, right = st.columns([5, 7])
with left:
    with st.container(border=True):
        st.subheader(tr("overview.funnel_snapshot"))
        if result is not None and result.n_entered > 0:
            top = bottlenecks.highest_drop_off if bottlenecks else None
            step = int(top["from_step"]) + 1 if top else None
            entity_label = tr("word.sessions" if result.config.entity == "session" else "word.users")
            st.plotly_chart(charts.funnel_chart(result.stages, step, entity_label), width="stretch")
            if top:
                bottleneck_box(tr("overview.bottleneck_title", transition=top["transition"]),
                               tr("overview.bottleneck_detail", drop=fmt_pct(top["drop_off_rate"]),
                                  lost=fmt_int(top["lost"]), entered=fmt_int(top["entered"])))
            st.page_link("app_pages/funnel.py", label=tr("overview.open_funnel"), icon=":material/arrow_forward:")
        else:
            no_funnel_state()

with right:
    with st.container(border=True):
        st.subheader(tr("overview.activity"))
        daily_plot = daily.copy()
        series = {"active_users": tr("kpi.daily_active"), "events": tr("kpi.daily_events")}
        if result is not None and result.n_converted > 0:
            k = len(result.config.stages)
            conv = result.entities[result.entities["reached"] == k][f"t{k - 1}"].dt.normalize().value_counts()
            daily_plot["conversions"] = daily_plot["day"].map(conv).fillna(0).astype(int)
            series["conversions"] = tr("kpi.daily_conversions")
        chosen = st.segmented_control(tr("overview.metric"), list(series), format_func=series.get,
                                      default="active_users", selection_mode="single", key="ov_metric")
        chosen = chosen or "active_users"
        st.plotly_chart(charts.daily_activity_chart(daily_plot, {chosen: series[chosen]}), width="stretch")
        st.caption(tr("overview.partial_day"))

with st.container(border=True):
    st.subheader(tr("overview.event_volume"))
    breakdown = sql_queries.event_breakdown(events)
    all_events = breakdown["event_name"].tolist()
    default = [e for e in (result.config.stages if result is not None else []) if e in all_events] or all_events[:4]
    selected = st.multiselect(tr("overview.event_filter"), all_events, default=default, key=f"ov_events_{dataset.key}")
    if selected:
        st.plotly_chart(charts.event_volume_chart(events, selected), width="stretch")
    else:
        st.info(tr("overview.pick_events"))
    with st.expander(tr("overview.event_table")):
        st.dataframe(breakdown.rename(columns={"event_name": tr("col.event"), "events": tr("col.events"),
                                               "unique_users": tr("col.unique_users")}),
                     hide_index=True, width="stretch")

with st.expander(tr("overview.definitions")):
    for key in ("total_users", "total_events", "active_users", "returning_rate", "conversions",
                "overall_conversion", "avg_time", "bottleneck"):
        st.markdown(f"- **{tr('kpi.' + key)}** — {tr('def.' + key)}")
    st.caption(tr("overview.period", start=f"{kpi['first_event']:%Y-%m-%d %H:%M}", end=f"{kpi['last_event']:%Y-%m-%d %H:%M}"))
