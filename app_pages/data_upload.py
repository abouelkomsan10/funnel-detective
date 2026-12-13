"""Data source selection, file upload, column mapping and validation report."""

from __future__ import annotations

import hashlib
import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.charts import INDIGO
from components.state import SOURCE_UPLOAD, get_dataset, hash_bytes, set_source, suggest_upload_funnel, tr
from components.ui import page_header, source_selector
from core.data_loader import (SAMPLE_DIR, TEMPLATE_DIR, DataLoadError, apply_column_mapping, empty_template,
                              load_event_file, missing_required_fields, suggest_column_mapping)
from core.formatting import fmt_int, fmt_pct
from core.reporting import to_safe_csv
from core.schema import ALL_SCHEMA_COLUMNS, REQUIRED_COLUMNS
from core.validation import ValidationReport, column_type_summary, validate_and_clean

NOT_MAPPED = "__none__"


@st.cache_data(show_spinner=False)
def _file_bytes(path: str) -> bytes:
    with open(path, "rb") as handle:
        return handle.read()


@st.cache_data(show_spinner=False, ttl="1h", max_entries=4)
def _parse_upload(raw: bytes, name: str) -> pd.DataFrame:
    return load_event_file(raw, name)


def _render_report(report: ValidationReport, events: pd.DataFrame) -> None:
    c = st.columns(6)
    c[0].metric(tr("data.rows_loaded"), fmt_int(report.input_rows), border=True)
    c[1].metric(tr("data.rows_valid"), fmt_int(report.output_rows), border=True)
    c[2].metric(tr("data.rows_removed"), fmt_int(report.removed_rows), border=True)
    c[3].metric(tr("data.columns"), fmt_int(report.input_columns), border=True)
    c[4].metric(tr("data.users"), fmt_int(report.n_users), border=True)
    c[5].metric(tr("data.event_types"), fmt_int(report.n_event_types), border=True)
    if report.min_timestamp is not None:
        st.caption(tr("data.time_span", start=f"{report.min_timestamp:%Y-%m-%d %H:%M}",
                      end=f"{report.max_timestamp:%Y-%m-%d %H:%M}"))

    st.markdown(f"#### {tr('data.checks')}")
    checks = [
        ("dq.missing_required", report.rows_missing_required_values, "warning"),
        ("dq.invalid_timestamps", report.invalid_timestamps, "warning"),
        ("dq.exact_duplicates", report.exact_duplicate_rows, "info"),
        ("dq.duplicate_ids", report.duplicate_event_ids, "warning"),
        ("dq.non_numeric_revenue", report.non_numeric_revenue, "warning"),
        ("dq.suspicious_ts", report.suspicious_timestamps, "warning"),
        ("dq.multi_group", report.users_in_multiple_experiment_groups, "warning"),
    ]
    cols = st.columns(2)
    for i, (key, count, level) in enumerate(checks):
        icon = "✅" if count == 0 else ("⚠️" if level == "warning" else "ℹ️")
        cols[i % 2].markdown(f"{icon} **{tr(key)}**: {fmt_int(count)}")
    st.caption(tr("data.cleaning_rules"))
    if report.missing_required_columns:
        st.error(tr("data.missing_required", cols=", ".join(report.missing_required_columns)))

    tabs = st.tabs([tr("data.tab_preview"), tr("data.tab_columns"), tr("data.tab_missing"), tr("data.tab_events")])
    with tabs[0]:
        st.dataframe(events.head(300), hide_index=True, width="stretch")
        st.caption(tr("data.preview_caption", n=fmt_int(min(300, len(events))), total=fmt_int(len(events))))
    with tabs[1]:
        profile = column_type_summary(events.drop(columns=["_row"], errors="ignore"))
        profile["missing_pct"] = profile["missing_pct"].map(fmt_pct)
        st.dataframe(profile.rename(columns={"column": tr("col.column"), "dtype": tr("col.type"),
                                             "missing": tr("col.missing"), "missing_pct": tr("col.missing_pct"),
                                             "distinct": tr("col.distinct"), "example": tr("col.example")}),
                     hide_index=True, width="stretch")
        present = [c for c in ALL_SCHEMA_COLUMNS if c in events.columns]
        absent = [c for c in ALL_SCHEMA_COLUMNS if c not in events.columns]
        st.caption(tr("data.present_columns", cols=", ".join(present)))
        if absent:
            st.caption(tr("data.absent_columns", cols=", ".join(absent)))
    with tabs[2]:
        missing = pd.Series(report.missing_values, dtype=float)
        if missing.sum() == 0:
            st.success(tr("data.no_missing"))
        else:
            share = missing / max(report.input_rows, 1)
            fig = go.Figure(go.Bar(x=share.index, y=share.values, marker_color=INDIGO,
                                   text=[f"{v:.1%}" for v in share.values], textposition="outside"))
            fig.update_yaxes(tickformat=".0%")
            fig.update_layout(height=300, margin=dict(l=10, r=10, t=20, b=10))
            st.plotly_chart(fig, width="stretch")
            st.caption(tr("data.missing_caption"))
    with tabs[3]:
        counts = events.groupby("event_name").agg(events=("user_id", "size"), users=("user_id", "nunique"))
        counts = counts.sort_values("events", ascending=False).reset_index()
        st.dataframe(counts.rename(columns={"event_name": tr("col.event"), "events": tr("col.events"),
                                           "users": tr("col.unique_users")}), hide_index=True, width="stretch")


page_header("data.title", "data.subtitle", get_dataset())

with st.container(border=True):
    st.markdown(f"#### {tr('data.choose_source')}")
    source_selector("_source_radio", horizontal=True)
    st.caption(tr("data.source_help"))

# --- Downloads ------------------------------------------------------------------
with st.expander(tr("data.downloads"), icon=":material/download:"):
    d = st.columns(4)
    files = [
        ("data.dl_ecommerce", SAMPLE_DIR / "demo_ecommerce.csv"),
        ("data.dl_education", SAMPLE_DIR / "demo_education.csv"),
        ("data.dl_hand", SAMPLE_DIR / "hand_verifiable_funnel.csv"),
    ]
    for col, (label, path) in zip(d, files):
        if path.exists():
            col.download_button(tr(label), _file_bytes(str(path)), file_name=path.name, mime="text/csv",
                                width="stretch", icon=":material/table_view:")
    template_path = TEMPLATE_DIR / "event_template.csv"
    template_bytes = _file_bytes(str(template_path)) if template_path.exists() else to_safe_csv(empty_template())
    d[3].download_button(tr("data.dl_template"), template_bytes, file_name="event_template.csv", mime="text/csv",
                         width="stretch", icon=":material/description:")
    st.caption(tr("data.schema_hint", required=", ".join(REQUIRED_COLUMNS)))

# --- Upload ---------------------------------------------------------------------
with st.container(border=True):
    st.markdown(f"#### {tr('data.upload_title')}")
    uploaded = st.file_uploader(tr("data.upload_label"), type=["csv", "xlsx", "json"], key="uploader",
                                help=tr("data.upload_help"))
    st.caption("🔒 " + tr("data.local_only"))

    if uploaded is not None:
        raw = uploaded.getvalue()
        file_hash = hash_bytes(raw)
        try:
            with st.spinner(tr("data.reading")):
                raw_df = _parse_upload(raw, uploaded.name)
        except DataLoadError as exc:
            st.error(tr("data.load_error", error=str(exc)))
            st.stop()

        c = st.columns(3)
        c[0].metric(tr("data.file_size"), f"{len(raw) / 1024:,.1f} KB", border=True)
        c[1].metric(tr("data.rows"), fmt_int(len(raw_df)), border=True)
        c[2].metric(tr("data.columns"), fmt_int(len(raw_df.columns)), border=True)
        st.markdown(f"**{tr('data.raw_preview')}**")
        st.dataframe(raw_df.head(50), hide_index=True, width="stretch")

        st.markdown(f"#### {tr('data.mapping_title')}")
        st.caption(tr("data.mapping_help"))
        suggestion = suggest_column_mapping(list(raw_df.columns))
        options = [NOT_MAPPED] + list(raw_df.columns)
        with st.form("mapping_form"):
            mapping: dict[str, str | None] = {}
            grid = st.columns(3)
            for i, field in enumerate(ALL_SCHEMA_COLUMNS):
                default = suggestion.get(field)
                label = field + (" *" if field in REQUIRED_COLUMNS else "")
                choice = grid[i % 3].selectbox(label, options, index=options.index(default) if default else 0,
                                               format_func=lambda o: tr("data.not_mapped") if o == NOT_MAPPED else o,
                                               key=f"map_{file_hash}_{field}")
                mapping[field] = None if choice == NOT_MAPPED else choice
            submitted = st.form_submit_button(tr("data.validate_button"), type="primary", icon=":material/check:")

        if submitted:
            missing = missing_required_fields(mapping)
            chosen = [v for v in mapping.values() if v]
            if missing:
                st.error(tr("data.mapping_missing", fields=", ".join(missing)))
            elif len(chosen) != len(set(chosen)):
                st.error(tr("data.mapping_duplicate"))
            else:
                with st.spinner(tr("data.validating")):
                    events, report = validate_and_clean(apply_column_mapping(raw_df, mapping))
                mapping_hash = hashlib.sha256(json.dumps(mapping, sort_keys=True).encode()).hexdigest()[:10]
                st.session_state["upload"] = {"name": uploaded.name, "hash": file_hash, "mapping_hash": mapping_hash,
                                              "events": events if report.is_usable else None, "report": report}
                if report.is_usable:
                    st.session_state["source"] = None  # force the reset performed by set_source
                    set_source(SOURCE_UPLOAD)
                    suggest_upload_funnel(events)
                    st.session_state["upload_success"] = True
                    st.rerun()
                else:
                    st.error(tr("data.not_usable"))
                    _render_report(report, events)

if st.session_state.pop("upload_success", False):
    st.success(tr("data.upload_success"))

# --- Active dataset report ----------------------------------------------------------
dataset = get_dataset()
st.markdown(f"### {tr('data.active_title')}")
if dataset is None:
    st.info(tr("empty.no_upload"))
else:
    if dataset.is_synthetic:
        st.caption("⚠️ " + tr("notice.synthetic"))
    st.markdown(f"**{dataset.name}**")
    _render_report(dataset.report, dataset.events)
