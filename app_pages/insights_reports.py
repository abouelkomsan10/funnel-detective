"""Smart insights (rule-based) and report exports."""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from components.state import export_name, current_funnel, describe_filters, filter_state, filtered_events, get_dataset, lang, tr
from components.ui import no_funnel_state, page_header, render_insight, require_dataset, synthetic_notice
from core.ab_testing import ABInputError, evaluate_ab_test, experiment_from_funnel
from core.formatting import fmt_int
from core.insights import generate_insights
from core.reporting import ReportContent, build_html_report, to_safe_csv
from core.retention import retention_summary
from core.segmentation import available_dimensions, compare_segments


@st.cache_data(show_spinner=False, ttl="1h", max_entries=8)
def _csv(_df: pd.DataFrame, key: tuple, name: str) -> bytes:
    return to_safe_csv(_df)


@st.cache_data(show_spinner=False, ttl="1h", max_entries=16)
def _insights(_result, _bottlenecks, _events, _all_events, _report, key: tuple, language: str):
    return generate_insights(_result, _events, language, validation=_report, all_events=_all_events,
                             bottlenecks=_bottlenecks)


page_header("ins.title", "ins.subtitle", get_dataset())
dataset = require_dataset()
if dataset is None:
    st.stop()
synthetic_notice(dataset)
events = filtered_events(dataset)
if events.empty:
    st.warning(tr("empty.filtered"))
    st.stop()
result, bottlenecks = current_funnel(dataset, events)
if result is None or result.n_entered == 0:
    no_funnel_state()
    st.stop()

key = (dataset.key, filter_state(dataset), result.config)
with st.spinner(tr("ins.generating")):
    insights = _insights(result, bottlenecks, events, dataset.events, dataset.report, key, lang())

tab_insights, tab_report = st.tabs([tr("ins.tab_insights"), tr("ins.tab_report")])

with tab_insights:
    st.info(tr("insights.rule_based_note"))
    counts = {p: sum(1 for i in insights if i.priority == p) for p in ("high", "medium", "low")}
    c = st.columns([1, 1, 1, 3])
    for col, p in zip(c, ("high", "medium", "low")):
        col.metric(tr(f"priority.{p}"), counts[p], border=True)
    chosen = c[3].pills(tr("ins.filter_priority"), ["high", "medium", "low"], selection_mode="multi",
                        default=["high", "medium", "low"], format_func=lambda p: tr(f"priority.{p}"), key="ins_filter")
    shown = [i for i in insights if i.priority in (chosen or [])]
    if not shown:
        st.info(tr("ins.none"))
    for idx, ins in enumerate(shown):
        render_insight(ins, expanded=idx < 2)
    st.download_button(tr("ins.download_json"),
                       json.dumps([i.to_dict() for i in insights], ensure_ascii=False, indent=2).encode("utf-8"),
                       export_name(dataset, "insights.json"), "application/json", icon=":material/data_object:")
    flat = pd.DataFrame([{**{k: v for k, v in i.to_dict().items() if k not in ("metrics", "possible_explanations",
                                                                              "investigation")},
                          "metrics": "; ".join(f"{k}: {v}" for k, v in i.metrics.items()),
                          "possible_explanations": " | ".join(i.possible_explanations),
                          "investigation": " | ".join(i.investigation)} for i in insights])
    st.download_button(tr("ins.download_csv"), to_safe_csv(flat), export_name(dataset, "insights.csv"), "text/csv",
                       icon=":material/download:")

with tab_report:
    st.markdown(tr("rep.intro"))
    dims = [d for d in available_dimensions(events)]
    c = st.columns(3)
    seg_dims = c[0].multiselect(tr("rep.segments"), dims, default=[d for d in ("device_type", "traffic_source")
                                                                   if d in dims],
                                format_func=lambda d: tr(f"dim.{d}"), key="rep_dims")
    ret_mode = c[1].radio(tr("ret.mode"), ["exact", "rolling"], format_func=lambda m: tr(f"ret.mode.{m}"),
                          horizontal=True, key="rep_ret_mode")
    ab_choice = c[2].radio(tr("rep.ab_source"), ["auto", "saved", "none"], key="rep_ab",
                           format_func=lambda o: tr(f"rep.ab.{o}"))

    report_signature = (key, lang(), tuple(seg_dims), ret_mode, ab_choice,
                        id(st.session_state.get("ab_report")) if ab_choice == "saved" else None)
    if st.button(tr("rep.generate"), type="primary", icon=":material/description:", key="rep_generate"):
        with st.spinner(tr("rep.building")):
            comparisons = [compare_segments(result, events, d, all_events=dataset.events) for d in seg_dims]
            ret = retention_summary(events, None, ret_mode)
            ab_result, ab_labels = None, ("A", "B")
            if ab_choice == "saved" and st.session_state.get("ab_report"):
                ab_result = st.session_state["ab_report"]["result"]
                ab_labels = st.session_state["ab_report"]["labels"]
            elif ab_choice == "auto" and "experiment_group" in events.columns:
                try:
                    data = experiment_from_funnel(result, events)
                    if len(data.table) == 2:
                        a, b = data.table.iloc[0], data.table.iloc[1]
                        ab_result = evaluate_ab_test(int(a["entered"]), int(a["converted"]),
                                                     int(b["entered"]), int(b["converted"]))
                        ab_labels = (str(a["group"]), str(b["group"]))
                except ABInputError:
                    ab_result = None
            date_range, filters = describe_filters(dataset)
            content = ReportContent(
                lang=lang(), dataset_name=dataset.name, is_synthetic=dataset.is_synthetic,
                source_description=tr("rep.source_demo") if dataset.is_synthetic else tr("rep.source_upload",
                                                                                         name=dataset.name),
                date_range=date_range, filters_description=filters, validation=dataset.report,
                result=result, bottlenecks=bottlenecks, insights=insights, segment_comparisons=comparisons,
                retention_summary=ret, retention_mode=ret_mode, retention_activity=tr("ret.any_event"),
                ab_result=ab_result, ab_labels=ab_labels,
                total_users=int(events["user_id"].nunique()), total_events=len(events),
            )
            # Remember which settings the report was built from, so a report never
            # outlives a change of dataset, filters, funnel, options or language.
            st.session_state["report_html"] = (report_signature, build_html_report(content))
        st.success(tr("rep.ready"))

    stored = st.session_state.get("report_html")
    report_html = stored[1] if stored and stored[0] == report_signature else None
    if stored and report_html is None:
        st.info(tr("rep.outdated"))
    if report_html:
        st.download_button(tr("rep.download_html"), report_html.encode("utf-8"),
                           export_name(dataset, "funnel_detective_report.html"), "text/html", icon=":material/download:", type="primary")
        st.caption(tr("rep.print_hint"))
        with st.expander(tr("rep.preview")):
            components.html(report_html, height=900, scrolling=True)

    st.divider()
    st.markdown(f"#### {tr('rep.csv_title')}")
    st.caption(tr("rep.csv_caption"))
    c = st.columns(3)
    c[0].download_button(tr("rep.csv_stages"), to_safe_csv(result.stages), export_name(dataset, "funnel_stages.csv"), "text/csv",
                         width="stretch")
    c[1].download_button(tr("rep.csv_transitions"), to_safe_csv(result.transitions), export_name(dataset, "funnel_transitions.csv"),
                         "text/csv", width="stretch")
    c[2].download_button(tr("rep.csv_entities"), _csv(result.entities, key, "entities"), export_name(dataset, "funnel_entities.csv"),
                         "text/csv", width="stretch")
    c = st.columns(3)
    clean = events.drop(columns=["_row"], errors="ignore")
    c[0].download_button(tr("rep.csv_events", n=fmt_int(len(clean))), _csv(clean, key, "events"), export_name(dataset, "clean_events.csv"),
                         "text/csv", width="stretch")
    c[1].download_button(tr("rep.csv_retention"), to_safe_csv(retention_summary(events, None, "exact")),
                         export_name(dataset, "retention_summary.csv"), "text/csv", width="stretch")
    c[2].download_button(tr("ins.download_csv"), to_safe_csv(flat), export_name(dataset, "insights.csv"), "text/csv", width="stretch",
                         key="rep_ins_csv")
