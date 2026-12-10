"""Funnel Detective — find where you lose your users.

Launch with:  streamlit run app.py
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent

st.set_page_config(
    page_title="Funnel Detective",
    page_icon=str(ROOT / "assets" / "icon.svg"),
    layout="wide",
    initial_sidebar_state="auto",  # open on desktop, collapsed on phones
)

from components.state import init_state, tr  # noqa: E402
from components.ui import inject_css, render_sidebar  # noqa: E402

init_state()
inject_css()
st.logo(str(ROOT / "assets" / "logo.svg"), icon_image=str(ROOT / "assets" / "icon.svg"), size="large")

pages = [
    st.Page("app_pages/overview.py", title=tr("nav.overview"), icon=":material/space_dashboard:", default=True),
    st.Page("app_pages/data_upload.py", title=tr("nav.data"), icon=":material/upload_file:"),
    st.Page("app_pages/funnel.py", title=tr("nav.funnel"), icon=":material/filter_alt:"),
    st.Page("app_pages/segmentation.py", title=tr("nav.segments"), icon=":material/groups:"),
    st.Page("app_pages/retention.py", title=tr("nav.retention"), icon=":material/event_repeat:"),
    st.Page("app_pages/ab_testing.py", title=tr("nav.ab"), icon=":material/science:"),
    st.Page("app_pages/insights_reports.py", title=tr("nav.insights"), icon=":material/lightbulb:"),
]

navigation = st.navigation(pages, position="sidebar")
render_sidebar()
navigation.run()
