"""End-to-end smoke tests of the Streamlit app, run headlessly with Streamlit's AppTest.

These run the real pages (app.py + st.navigation) on the synthetic demo data, so the
same checks work on Windows and in Linux CI before deploying to Streamlit Community Cloud.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
PAGES = {
    "app_pages/overview.py": "Overview",
    "app_pages/data_upload.py": "Data Upload",
    "app_pages/funnel.py": "Funnel Builder & Analysis",
    "app_pages/segmentation.py": "User Segmentation",
    "app_pages/retention.py": "Retention Analysis",
    "app_pages/ab_testing.py": "A/B Testing Lab",
    "app_pages/insights_reports.py": "Smart Insights & Reports",
}


def _start() -> AppTest:
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def _page_html(at: AppTest) -> str:
    return "\n".join(str(m.value) for m in at.markdown)


@pytest.mark.parametrize("page, title", list(PAGES.items()))
def test_every_page_renders_without_errors(page, title):
    at = _start()
    at.switch_page(page)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert f"<h1>{title}</h1>" in _page_html(at)


def test_ab_result_saved_and_included_in_report():
    at = _start()
    at.switch_page("app_pages/ab_testing.py")
    at.run()
    next(b for b in at.button if b.label == "Calculate").click()
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    next(b for b in at.button if b.label == "Use this result in the report" and b.key == "ab_use_manual").click()
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    saved = at.session_state["ab_report"]["result"]
    assert (saved.n_a, saved.x_a, saved.n_b, saved.x_b) == (5000, 400, 5000, 460)

    at.switch_page("app_pages/insights_reports.py")
    at.run()
    at.radio(key="rep_ab").set_value("saved")
    at.run()
    next(b for b in at.button if b.key == "rep_generate").click()
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    _signature, html = at.session_state["report_html"]
    assert "6. A/B test" in html and "8.00%" in html and "9.20%" in html
    assert "SYNTHETIC" in html
