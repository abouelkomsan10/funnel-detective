"""Segment comparison of the configured funnel."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components import charts
from components.state import export_name, current_funnel, filter_state, filtered_events, get_dataset, tr
from components.ui import no_funnel_state, page_header, require_dataset, synthetic_notice
from core.formatting import fmt_duration, fmt_int, fmt_pct, fmt_pp, fmt_p, fmt_pvalue
from core.reporting import to_safe_csv
from core.segmentation import (INSUFFICIENT_SAMPLE, MISSING_LABEL, SegmentComparison, available_dimensions, compare_segments,
                               underperforming_segments)


@st.cache_data(show_spinner=False, ttl="1h", max_entries=24)
def _compare(_result, _events, _all_events, key: tuple, dimension: str, min_sample: int, alpha: float) -> SegmentComparison:
    return compare_segments(_result, _events, dimension, min_sample=min_sample, alpha=alpha, all_events=_all_events)


page_header("seg.title", "seg.subtitle", get_dataset())
dataset = require_dataset()
if dataset is None:
    st.stop()
synthetic_notice(dataset)
events = filtered_events(dataset)
if events.empty:
    st.warning(tr("empty.filtered"))
    st.stop()
result, _ = current_funnel(dataset, events)
if result is None or result.n_entered == 0:
    no_funnel_state()
    st.stop()

dims = available_dimensions(events)
with st.container(border=True):
    c = st.columns([2, 3, 1.3, 1])
    dimension = c[0].selectbox(tr("seg.dimension"), dims, format_func=lambda d: tr(f"dim.{d}"), key=f"seg_dim_{dataset.key}")
    min_sample = c[2].number_input(tr("seg.min_sample"), min_value=INSUFFICIENT_SAMPLE, max_value=100_000, value=100,
                                   step=10, help=tr("seg.min_sample_help"), key="seg_min")
    alpha = c[3].selectbox(tr("common.alpha"), [0.01, 0.05, 0.10], index=1, key="seg_alpha")
    st.caption(tr("seg.funnel_caption", stages=" → ".join(result.config.stages)))

with st.spinner(tr("common.calculating")):
    key = (dataset.key, filter_state(dataset), result.config)
    comparison = _compare(result, events, dataset.events, key, dimension, int(min_sample), float(alpha))

table = comparison.table
if table.empty:
    st.info(tr("seg.no_segments"))
    st.stop()

all_segments = table["segment"].tolist()
# Tiny "(missing)" buckets distort chart scales, so they are opt-in.
default_segments = [s for s in all_segments if s != MISSING_LABEL][:8] or all_segments[:8]
selected = c[1].multiselect(tr("seg.segments"), all_segments, default=default_segments, key=f"seg_sel_{dimension}_{dataset.key}",
                            help=tr("seg.segments_help"))
if len(selected) < 2:
    st.info(tr("seg.pick_two"))
    st.stop()
view = table[table["segment"].isin(selected)].reset_index(drop=True)

small = view[view["sample_flag"] != "ok"]
if len(small):
    st.warning(tr("seg.small_warning", segments=", ".join(f"{s} (n={fmt_int(n)})" for s, n in
                                                          zip(small["segment"], small["entities"])),
                  min=fmt_int(min_sample)))

weak = underperforming_segments(comparison)
weak = weak[weak["segment"].isin(selected)]
if len(weak):
    for _, row in weak.iterrows():
        st.error(tr("seg.weak_found", segment=row["segment"], rate=fmt_pct(row["conversion_rate"]),
                    rest=fmt_pct(row["rest_conversion_rate"]), p=fmt_p(row["p_adjusted"])))
else:
    st.success(tr("seg.no_weak"))

left, right = st.columns(2)
with left:
    with st.container(border=True):
        st.subheader(tr("seg.conversion_chart"))
        st.plotly_chart(charts.segment_conversion_chart(view, result.overall_conversion, tr("seg.overall")),
                        width="stretch")
        st.caption(tr("seg.chart_caption"))
with right:
    with st.container(border=True):
        st.subheader(tr("seg.funnel_chart"))
        st.plotly_chart(charts.segment_funnel_chart(
            comparison.stage_counts[comparison.stage_counts["segment"].isin(selected)]), width="stretch")

with st.container(border=True):
    st.subheader(tr("seg.table_title"))
    display = pd.DataFrame({
        tr("col.segment"): view["segment"],
        tr("col.entities"): view["entities"].map(fmt_int),
        tr("col.share"): view["share"].map(fmt_pct),
        tr("col.converted"): view["converted"].map(fmt_int),
        tr("col.conversion"): view["conversion_rate"].map(fmt_pct),
        tr("col.ci"): [f"{fmt_pct(lo)} – {fmt_pct(hi)}" for lo, hi in zip(view["ci_low"], view["ci_high"])],
        tr("col.diff_vs_rest"): view["difference_vs_rest"].map(fmt_pp),
        tr("col.p_adjusted"): view["p_adjusted"].map(fmt_pvalue),
        tr("col.median_time"): view["median_time_to_convert"].map(fmt_duration),
        tr("col.sample"): view["sample_flag"].map(lambda f: tr(f"sample.{f}")),
        tr("col.significant"): view["significant"].map(lambda s: "✔" if s else ""),
    })
    st.dataframe(display, hide_index=True, width="stretch")
    st.download_button(tr("common.download_csv"), to_safe_csv(view), export_name(dataset, f"segments_{dimension}.csv"), "text/csv",
                       icon=":material/download:")

with st.container(border=True):
    st.subheader(tr("seg.dropoff_heatmap"))
    trans = comparison.transitions[comparison.transitions["segment"].isin(selected)]
    st.plotly_chart(charts.dropoff_heatmap(trans), width="stretch")

    pairs = st.columns(2)
    seg_a = pairs[0].selectbox(tr("seg.compare_a"), selected, index=0, key=f"seg_a_{dataset.key}")
    seg_b = pairs[1].selectbox(tr("seg.compare_b"), selected, index=1 if len(selected) > 1 else 0, key=f"seg_b_{dataset.key}")
    a = trans[trans["segment"] == seg_a].set_index("transition")
    b = trans[trans["segment"] == seg_b].set_index("transition")
    order = a.sort_values("from_step").index
    st.dataframe(pd.DataFrame({
        tr("col.transition"): order,
        f"{seg_a} — {tr('col.conversion')}": a.loc[order, "conversion_rate"].map(fmt_pct).values,
        f"{seg_b} — {tr('col.conversion')}": b.reindex(order)["conversion_rate"].map(fmt_pct).values,
        tr("seg.pp_difference"): (b.reindex(order)["conversion_rate"] - a.loc[order, "conversion_rate"]).map(fmt_pp).values,
    }), hide_index=True, width="stretch")

with st.expander(tr("seg.method_title")):
    st.markdown(tr("seg.method_text"))
