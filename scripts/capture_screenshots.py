"""Capture full-page screenshots of the running app with headless Edge/Chrome.

Usage (app must be running: streamlit run app.py):
    python scripts/capture_screenshots.py [--base http://localhost:8501] [--browser PATH]

Uses the Chrome DevTools Protocol through the `websockets` package (installed
with Streamlit), so no extra dependency is needed. Each page is opened in a
fresh session, which shows the default synthetic e-commerce demo dataset.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import websockets

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "docs" / "screenshots"
PAGES = [
    ("01_overview", ""),
    ("02_data_upload", "data_upload"),
    ("03_funnel_analysis", "funnel"),
    ("04_segmentation", "segmentation"),
    ("05_retention", "retention"),
    ("06_ab_testing", "ab_testing"),
    ("07_insights", "insights_reports"),
]
CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
]
WIDTH = 1440
MAX_HEIGHT = 2600


class CDP:
    def __init__(self, ws):
        self.ws = ws
        self.next_id = 0

    async def call(self, method: str, **params):
        self.next_id += 1
        message_id = self.next_id
        await self.ws.send(json.dumps({"id": message_id, "method": method, "params": params}))
        while True:
            reply = json.loads(await self.ws.recv())
            if reply.get("id") == message_id:
                if "error" in reply:
                    raise RuntimeError(reply["error"])
                return reply.get("result", {})


async def capture(base: str, browser: str, dark: bool) -> None:
    port = 9333
    profile = tempfile.mkdtemp(prefix="fd_shots_")
    proc = subprocess.Popen([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                             f"--remote-debugging-port={port}", f"--user-data-dir={profile}",
                             f"--window-size={WIDTH},900", "about:blank"])
    try:
        for _ in range(50):
            try:
                targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json"))
                break
            except OSError:
                time.sleep(0.2)
        page = next(t for t in targets if t["type"] == "page")
        async with websockets.connect(page["webSocketDebuggerUrl"], max_size=50_000_000) as ws:
            cdp = CDP(ws)
            await cdp.call("Page.enable")
            if dark:
                await cdp.call("Emulation.setEmulatedMedia",
                               features=[{"name": "prefers-color-scheme", "value": "dark"}])
            suffix = "_dark" if dark else ""
            pages = PAGES if not dark else PAGES[:1] + PAGES[2:3]
            # A tall viewport is set *before* loading, so the layout (and the
            # fixed sidebar) is computed once at the final size.
            await cdp.call("Emulation.setDeviceMetricsOverride", width=WIDTH, height=MAX_HEIGHT,
                           deviceScaleFactor=1, mobile=False)
            for name, path in pages:
                await cdp.call("Page.navigate", url=f"{base}/{path}")
                await asyncio.sleep(15)  # let Streamlit run the script and render charts
                result = await cdp.call("Runtime.evaluate", returnByValue=True, expression=(
                    "Math.max(...[...document.querySelectorAll('[data-testid=stMainBlockContainer]')]"
                    ".map(e => e.getBoundingClientRect().bottom), 900)"))
                height = min(int(result["result"]["value"]) + 30, MAX_HEIGHT)
                shot = await cdp.call("Page.captureScreenshot", format="png",
                                      clip={"x": 0, "y": 0, "width": WIDTH, "height": height, "scale": 1})
                target = OUT_DIR / f"{name}{suffix}.png"
                target.write_bytes(base64.b64decode(shot["data"]))
                print(f"saved {target.relative_to(ROOT)} ({height}px)")
    finally:
        proc.terminate()
        proc.wait(timeout=10)
        shutil.rmtree(profile, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://localhost:8501")
    parser.add_argument("--browser", default=next((c for c in CANDIDATES if Path(c).exists()), None))
    args = parser.parse_args()
    if not args.browser:
        raise SystemExit("Edge or Chrome not found; pass --browser PATH")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    asyncio.run(capture(args.base, args.browser, dark=False))
    asyncio.run(capture(args.base, args.browser, dark=True))


if __name__ == "__main__":
    main()
