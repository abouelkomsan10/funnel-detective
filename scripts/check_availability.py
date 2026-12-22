"""Check that the public dashboard really works, using one ordinary browser visit.

An HTTP 200 is not evidence of availability: Streamlit Community Cloud also returns 200 for
its "app is asleep" page. This script therefore opens the app in Google Chrome and looks for
content that only a running app can render: the page title, a calculated KPI and the chart.

It never presses the wake-up button. A sleeping app is reported, not hidden.
Requires ``playwright`` and an installed Google Chrome; the app itself needs neither.

Exit codes: 0 = available, 1 = sleeping, broken or unreachable.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

DEFAULT_URL = "https://funnel-detective.streamlit.app/"
SLEEP_PATTERN = re.compile(r"get this app back up|app has gone to sleep|app is asleep", re.I)
ERROR_PATTERN = re.compile(r"error running app|this app has encountered an error|app has gone over its resource limits", re.I)
KPI_PATTERN = re.compile(r"Total unique users\D{0,40}?(\d[\d,]*)")

# Read every frame, because Community Cloud serves the app inside an iframe.
PROBE_JS = """() => ({
  text: document.body ? document.body.innerText : "",
  title: [...document.querySelectorAll("h1")].some(h => h.innerText.trim() === "Overview"),
  chart: !!document.querySelector(".js-plotly-plot .main-svg"),
  exception: !!document.querySelector('[data-testid="stException"]'),
})"""


def probe(page) -> tuple[str | None, str]:
    """Return (state, detail). State is None while the page is still loading."""
    missing = "no dashboard content rendered"
    for frame in page.frames:
        try:
            data = frame.evaluate(PROBE_JS)
        except PlaywrightError:  # the frame navigated or detached; look again on the next poll
            continue
        if SLEEP_PATTERN.search(data["text"]):
            return "sleeping", "the sleep page is shown; a visitor has to wake the app"
        if data["exception"] or ERROR_PATTERN.search(data["text"]):
            return "error", "the app shows an error instead of the dashboard"
        kpi = KPI_PATTERN.search(data["text"])
        if data["title"] and kpi and data["chart"]:
            return "available", f"title, chart and KPI rendered (total unique users: {kpi.group(1)})"
        if data["title"]:
            missing = "the page opened, but " + ("the chart" if kpi else "the KPI") + " did not render"
    return None, missing


def visit(browser, url: str, timeout: float, screenshot: Path | None) -> tuple[str, str, int | None]:
    """Open the app once and wait for a definite state."""
    page = browser.new_page(viewport={"width": 1280, "height": 900}, locale="en-US")
    status = None
    deadline = time.monotonic() + timeout
    try:
        try:
            response = page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)
            status = response.status if response else None
        except PlaywrightError as exc:
            return "unreachable", str(exc).splitlines()[0], None
        while True:
            state, detail = probe(page)
            if state:
                break
            if time.monotonic() >= deadline:
                state, detail = "unavailable", f"{detail} within {timeout:g} s"
                break
            page.wait_for_timeout(1000)
        if status is not None and status >= 400 and state != "available":
            detail += f" (HTTP {status})"
        return state, detail, status
    finally:
        if screenshot:
            try:
                screenshot.parent.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(screenshot))
            except (PlaywrightError, OSError) as exc:
                print(f"Screenshot not saved: {str(exc).splitlines()[0]}", file=sys.stderr)
        page.close()


def report(url: str, state: str, detail: str, status: int | None, seconds: float) -> None:
    """Print the result and, on GitHub Actions, add an annotation and a run summary."""
    checked = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    print(f"{checked} | {state.upper()} | {detail} | HTTP {status} | {seconds:.0f} s")
    if os.environ.get("GITHUB_ACTIONS") == "true" and state != "available":
        print(f"::error title=Dashboard {state}::{detail}")
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(f"## Dashboard: {state}\n\n| Field | Value |\n|---|---|\n| App | {url} |\n| Checked | {checked} |\n"
                     f"| Result | {detail} |\n| HTTP status (information only) | {status} |\n| Duration | {seconds:.0f} s |\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--timeout", type=float, default=60, help="seconds to wait for the dashboard, per visit")
    parser.add_argument("--retry-delay", type=float, default=30, help="pause before the single retry; 0 disables it")
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()

    started = time.monotonic()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        try:
            state, detail, status = visit(browser, args.url, args.timeout, args.screenshot)
            # One retry filters out brief network faults. A sleeping app is a definite result.
            if state not in ("available", "sleeping") and args.retry_delay > 0:
                print(f"First visit: {state} ({detail}). Retrying once.")
                time.sleep(args.retry_delay)
                state, detail, status = visit(browser, args.url, args.timeout, args.screenshot)
        finally:
            browser.close()
    report(args.url, state, detail, status, time.monotonic() - started)
    return 0 if state == "available" else 1


if __name__ == "__main__":
    sys.exit(main())
