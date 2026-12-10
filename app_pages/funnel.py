"""Funnel builder and sequential funnel analysis."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components import charts
from components.state import (export_name, WINDOW_UNITS, current_funnel, filtered_events, get_dataset, persistent_widget,
                              session_analysis_available, set_funnel_stages, tr)
from components.ui import bottleneck_box, kpi_card, page_header, require_dataset, synthetic_notice
from core.bottlenecks import transition_trend
from core.formatting import fmt_duration, fmt_int, fmt_pct, fmt_pp, fmt_p, fmt_pvalue
from core.funnel_engine import ENTITY_SESSION, ENTITY_USER, FUNNEL_TEMPLATES, conversion_trend, naive_event_counts
from core.reporting import to_safe_csv

ss = st.session_state

page_header("funnel.title", "funnel.subtitle", get_dataset())
dataset = require_dataset()
if dataset is None:
    st.stop()
synthetic_notice(dataset)
events = filtered_events(dataset)
event_counts = dataset.events["event_name"].value_counts()
available = event_counts.index.tolist()


# --- stage list callbacks ---------------------------------------------------------
def _stage_changed(stage_id: int) -> None:
    for stage in ss["funnel_stages"]:
        if stage["id"] == stage_id:
            stage["event"] = ss[f"stage_sel_{stage_id}"]


def _move(index: int, offset: int) -> None:
    stages = ss["funnel_stages"]
    j = index + offset
    if 0 <= j < len(stages):
        stages[index], stages[j] = stages[j], stages[index]


def _remove(index: int) -> None:
    ss["funnel_stages"].pop(index)


def _add_stage() -> None:
    event = ss.get("_new_stage_event")
    if event:
        ss["stage_seq"] += 1
        ss["funnel_stages"].append({"id": ss["stage_seq"], "event": event})


TEMPLATE_KEY = f"_template_choice_{dataset.key}"


def _apply_template() -> None:
    template = ss.get(TEMPLATE_KEY)
    if template == "custom":
        set_funnel_stages([])
    elif template in FUNNEL_TEMPLATES:
        set_funnel_stages(FUNNEL_TEMPLATES[template])


# --- builder --------------------------------------------------------------------------
with st.container(border=True):
    st.markdown(f"#### {tr('funnel.builder')}")
    t1, t2 = st.columns([3, 1], vertical_alignment="bottom")
    templates = list(FUNNEL_TEMPLATES) + ["custom"]
    current_stages = [s["event"] for s in ss["funnel_stages"]]
    matching = next((k for k, v in FUNNEL_TEMPLATES.items() if v == current_stages), "custom")
    t1.selectbox(tr("funnel.template"), templates, index=templates.index(matching), key=TEMPLATE_KEY,
                 format_func=lambda k: tr(f"template.{k}") + (
                     "" if k == "custom" else f"  —  {' → '.join(FUNNEL_TEMPLATES[k])}"))
    t2.button(tr("funnel.apply_template"), on_click=_apply_template, width="stretch", icon=":material/auto_fix_high:")
    choice = ss.get(TEMPLATE_KEY)
    if choice in FUNNEL_TEMPLATES:
        missing = [e for e in FUNNEL_TEMPLATES[choice] if e not in set(available)]
        if missing:
            st.caption("⚠️ " + tr("funnel.template_missing", events=", ".join(missing)))

    st.markdown(f"**{tr('funnel.stages')}**")
    stages = ss["funnel_stages"]
    if not stages:
        st.caption(tr("funnel.no_stages"))
    for i, stage in enumerate(stages):
        # The keyed container lets CSS keep this row on one line on phones.
        cols = st.container(key=f"stagerow_{stage['id']}").columns([0.5, 6, 0.8, 0.8, 0.8],
                                                                    vertical_alignment="center")
        cols[0].markdown(f"**{i + 1}.**")
        options = available if stage["event"] in available else [stage["event"]] + available
        ss[f"stage_sel_{stage['id']}"] = stage["event"]
        cols[1].selectbox(tr("funnel.stage_n", n=i + 1), options, key=f"stage_sel_{stage['id']}",
                          label_visibility="collapsed", on_change=_stage_changed, args=(stage["id"],),
                          format_func=lambda e: f"{e}  ({fmt_int(event_counts.get(e, 0))})")
        # Text glyphs (not icon-only buttons) so screen readers announce a name.
        cols[2].button("↑", key=f"up_{stage['id']}", on_click=_move, args=(i, -1),
                       disabled=i == 0, help=tr("funnel.move_up"), width="stretch")
        cols[3].button("↓", key=f"down_{stage['id']}", on_click=_move,
                       args=(i, 1), disabled=i == len(stages) - 1, help=tr("funnel.move_down"), width="stretch")
        cols[4].button("✕", key=f"rm_{stage['id']}", on_click=_remove, args=(i,),
                       help=tr("funnel.remove"), width="stretch")
        if stage["event"] not in event_counts.index:
            st.caption("⚠️ " + tr("funnel.event_not_found", event=stage["event"]))

    a1, a2 = st.columns([3, 1], vertical_alignment="bottom")
    a1.selectbox(tr("funnel.add_label"), available, key="_new_stage_event",
                 format_func=lambda e: f"{e}  ({fmt_int(event_counts.get(e, 0))})")
    a2.button(tr("funnel.add_stage"), on_click=_add_stage, icon=":material/add:", width="stretch")

    st.divider()
    w1, w2, w3, w4 = st.columns([1.3, 1, 1, 2], vertical_alignment="bottom")
    with w1:
        persistent_widget(st.toggle, tr("funnel.window_toggle"), "window_enabled", help=tr("funnel.window_help"))
    with w2:
        persistent_widget(st.number_input, tr("funnel.window_value"), "window_value", min_value=1, max_value=10_000,
                          step=1, disabled=not ss["window_enabled"])
    with w3:
        persistent_widget(st.selectbox, tr("funnel.window_unit"), "window_unit", options=list(WINDOW_UNITS),
                          format_func=lambda u: tr(f"unit.{u}"), disabled=not ss["window_enabled"])
    with w4:
        session_ok = session_analysis_available(events)
        if not session_ok and ss.get("entity") == ENTITY_SESSION:
            ss["entity"] = ENTITY_USER
        persistent_widget(st.radio, tr("funnel.entity"), "entity", options=[ENTITY_USER, ENTITY_SESSION],
                          format_func=lambda e: tr(f"entity.{e}"), horizontal=True, disabled=not session_ok,
                          help=tr("funnel.entity_help") if session_ok else tr("funnel.session_unavailable"))

# --- results ---------------------------------------------------------------------------
stage_names = [s["event"] for s in ss["funnel_stages"]]
if len(stage_names) < 2:
    st.info(tr("funnel.need_two"))
    st.stop()
if events.empty:
    st.warning(tr("empty.filtered"))
    st.stop()

with st.spinner(tr("common.calculating")):
    result, bottlenecks = current_funnel(dataset, events)
if result is None:
    st.warning(tr("funnel.invalid_config"))
    st.stop()

for note in result.notes:
    if note.startswith("missing_stage_events:"):
        st.warning(tr("funnel.missing_events_warning", events=note.split(":", 1)[1]))
if result.n_entered == 0:
    st.warning(tr("funnel.nobody_entered", stage=stage_names[0]))
    st.stop()

entity_label = tr("word.sessions" if result.config.entity == ENTITY_SESSION else "word.users")
c = st.columns(4)
kpi_card(c[0], tr("funnel.kpi_entered"), fmt_int(result.n_entered), tr("def.entered"), stage_names[0])
kpi_card(c[1], tr("funnel.kpi_converted"), fmt_int(result.n_converted), tr("def.conversions"), stage_names[-1])
kpi_card(c[2], tr("kpi.overall_conversion"), fmt_pct(result.overall_conversion), tr("def.overall_conversion"))
kpi_card(c[3], tr("funnel.kpi_median_time"), fmt_duration(result.median_time_to_convert), tr("def.median_time"),
         tr("funnel.mean_caption", value=fmt_duration(result.mean_time_to_convert)))

top = bottlenecks.highest_drop_off
highlight_step = int(top["from_step"]) if top else None

left, right = st.columns([7, 5])
with left:
    with st.container(border=True):
        st.subheader(tr("funnel.chart_title"))
        st.plotly_chart(charts.funnel_chart(result.stages, highlight_step + 1 if highlight_step else None,
                                            entity_label), width="stretch")
        st.caption(tr("funnel.chart_caption"))
with right:
    with st.container(border=True):
        st.subheader(tr("funnel.bottlenecks"))
        if top:
            bottleneck_box(tr("bn.highest_drop") + f": {top['transition']}",
                           tr("bn.highest_drop_detail", drop=fmt_pct(top["drop_off_rate"]), entered=fmt_int(top["entered"]),
                              entity=entity_label, lost=fmt_int(top["lost"])))
        big = bottlenecks.largest_absolute_loss
        if big:
            bottleneck_box(tr("bn.largest_loss") + f": {big['transition']}",
                           tr("bn.largest_loss_detail", lost=fmt_int(big["lost"]), entity=entity_label,
                              drop=fmt_pct(big["drop_off_rate"])), "warn")
        if bottlenecks.slow_transitions:
            for slow in bottlenecks.slow_transitions:
                bottleneck_box(tr("bn.slow") + f": {slow['transition']}",
                               tr("bn.slow_detail", median=fmt_duration(slow["median_seconds"]),
                                  ratio=f"{slow['ratio_to_typical']:.1f}",
                                  typical=fmt_duration(bottlenecks.median_of_medians)), "warn")
        else:
            bottleneck_box(tr("bn.slow"), tr("bn.none"), "info")
        for change in (bottlenecks.trend_change, bottlenecks.transition_trend_change):
            if change is None:
                continue
            sig = change.p_value < 0.05
            bottleneck_box(tr("bn.trend") + f" ({change.scope or tr('insight.affected.whole_funnel')})",
                           tr("bn.trend_detail", first=fmt_pct(change.first_rate), p1=change.first_period,
                              second=fmt_pct(change.second_rate), p2=change.second_period, diff=fmt_pp(change.change),
                              p=fmt_p(change.p_value),
                              verdict=tr("bn.trend_sig") if sig else tr("bn.trend_nosig")),
                           "warn" if sig and change.change < 0 else "info")
        st.caption(tr("bn.concepts_note"))

tabs = st.tabs([tr("funnel.tab_table"), tr("funnel.tab_dropoff"), tr("funnel.tab_trend"), tr("funnel.tab_naive"),
                tr("funnel.tab_method")])

with tabs[0]:
    stage_table = result.stages.assign(
        conversion_from_previous=result.stages["conversion_from_previous"].map(fmt_pct),
        conversion_from_start=result.stages["conversion_from_start"].map(fmt_pct))
    st.dataframe(stage_table.rename(columns={"step": tr("col.step"), "stage": tr("col.stage"),
                                             "entities": tr(f"entity.{result.config.entity}"),
                                             "conversion_from_previous": tr("col.conv_prev"),
                                             "conversion_from_start": tr("col.conv_start")}),
                 hide_index=True, width="stretch")
    trans = result.transitions
    trans_view = pd.DataFrame({
        tr("col.transition"): trans["transition"],
        tr("col.entered"): trans["entered"],
        tr("col.converted"): trans["converted"],
        tr("col.lost"): trans["lost"],
        tr("col.conversion"): trans["conversion_rate"].map(fmt_pct),
        tr("col.drop_off"): trans["drop_off_rate"].map(fmt_pct),
        tr("col.median_time"): trans["median_seconds"].map(fmt_duration),
        tr("col.p75_time"): trans["p75_seconds"].map(fmt_duration),
    })
    st.dataframe(trans_view, hide_index=True, width="stretch")
    d1, d2 = st.columns(2)
    d1.download_button(tr("common.download_csv") + " — " + tr("funnel.stages"), to_safe_csv(result.stages),
                       export_name(dataset, "funnel_stages.csv"), "text/csv", icon=":material/download:")
    d2.download_button(tr("common.download_csv") + " — " + tr("funnel.transitions"), to_safe_csv(trans),
                       export_name(dataset, "funnel_transitions.csv"), "text/csv", icon=":material/download:")

with tabs[1]:
    st.plotly_chart(charts.dropoff_chart(result.transitions, highlight_step), width="stretch")
    st.caption(tr("funnel.dropoff_caption"))

with tabs[2]:
    g1, g2 = st.columns([1, 2])
    freq = g1.segmented_control(tr("funnel.granularity"), ["W", "D"], default="W", key="fn_freq",
                                format_func=lambda f: tr(f"freq.{f}")) or "W"
    scope_options = [0] + list(range(1, len(stage_names)))
    scope = g2.selectbox(tr("funnel.trend_scope"), scope_options, key="fn_trend_scope",
                         format_func=lambda s: tr("insight.affected.whole_funnel") if s == 0
                         else result.transitions.iloc[s - 1]["transition"])
    trend = conversion_trend(result, freq) if scope == 0 else transition_trend(result, scope, freq)
    if trend.empty:
        st.info(tr("funnel.no_trend"))
    else:
        st.plotly_chart(charts.trend_chart(trend, tr("kpi.overall_conversion"), tr("funnel.incomplete")),
                        width="stretch")
        st.caption(tr("funnel.trend_caption"))

with tabs[3]:
    naive = naive_event_counts(events, stage_names)
    compare = pd.DataFrame({
        tr("col.stage"): naive["stage"],
        tr("funnel.naive_events"): naive["event_count"].map(fmt_int),
        tr("funnel.naive_users"): naive["unique_users"].map(fmt_int),
        tr("funnel.naive_conv"): naive["naive_conversion_from_start"].map(fmt_pct),
        tr("funnel.seq_users"): result.stages["entities"].map(fmt_int),
        tr("funnel.seq_conv"): result.stages["conversion_from_start"].map(fmt_pct),
    })
    st.dataframe(compare, hide_index=True, width="stretch")
    st.markdown(tr("funnel.naive_explanation"))

with tabs[4]:
    st.markdown(tr("funnel.method_text"))
