"""Screenshot the Streamlit dashboard for the README.

    python scripts/dashboard_screenshot.py

Starts the app on a spare port, waits for it to finish rendering, and writes
docs/figures/dashboard.png. Needs playwright and a chromium build:

    pip install playwright
    PLAYWRIGHT_BROWSERS_PATH=.tools/playwright python -m playwright install chromium

The browsers live under .tools/ (gitignored) so a 1 GB download never reaches the repo or
the system drive; this script points PLAYWRIGHT_BROWSERS_PATH there itself if it is unset.

Waiting is the whole difficulty. Streamlit streams the page in over a websocket, so the HTTP
response arrives long before the content does, and pydeck's map is drawn in WebGL after that.
We therefore wait for a known element, then for the DOM to stop changing, rather than for a
fixed number of seconds.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "figures" / "dashboard.png"
PY = ROOT / ".venv" / "Scripts" / "python.exe"
if not PY.exists():
    PY = Path(sys.executable)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def settled(page, attempts: int = 40, pause: float = 0.5) -> None:
    """Wait until the rendered HTML stops growing: Streamlit streams it in."""
    last = -1
    for _ in range(attempts):
        page.wait_for_timeout(int(pause * 1000))
        size = page.evaluate("document.body.innerHTML.length")
        if size == last:
            return
        last = size


def trim(path: Path, pad: int = 24) -> None:
    """Crop the uniform white margin. The clip above is in CSS pixels and the page's own
    padding is not, so a fixed clip always leaves a band of nothing at top and bottom."""
    from PIL import Image, ImageChops

    img = Image.open(path).convert("RGB")
    bg = Image.new("RGB", img.size, img.getpixel((0, 0)))
    box = ImageChops.difference(img, bg).getbbox()
    if not box:
        return
    x0, y0, x1, y1 = box
    img.crop((max(0, x0 - pad), max(0, y0 - pad),
              min(img.width, x1 + pad), min(img.height, y1 + pad))).save(path)


def main() -> int:
    from playwright.sync_api import sync_playwright

    port = free_port()
    env = {**os.environ, "PYTHONUNBUFFERED": "1"}
    proc = subprocess.Popen(
        [str(PY), "-m", "streamlit", "run", str(ROOT / "dashboard" / "app.py"),
         "--server.headless", "true", "--server.port", str(port),
         "--server.address", "127.0.0.1", "--browser.gatherUsageStats", "false"],
        cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(60):                      # the server needs a few seconds to bind
            if proc.poll() is not None:
                print(proc.stdout.read() if proc.stdout else "streamlit exited")
                return 1
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=1):
                    break
            except OSError:
                time.sleep(1)
        else:
            print(f"streamlit never listened on {port}")
            return 1

        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1500, "height": 1000},
                                    device_scale_factor=2)
            page.goto(url, wait_until="networkidle", timeout=60_000)
            page.wait_for_selector("[data-testid='stMetric'], h1", timeout=60_000)
            settled(page)
            # Streamlit's own chrome -- the Deploy button and hamburger -- says nothing about
            # the project and dates the image to a framework version.
            page.add_style_tag(content="""
                [data-testid='stToolbar'], [data-testid='stDecoration'],
                header, #MainMenu, footer { display: none !important; }
                [data-testid='stAppViewContainer'] > .main { padding-top: 1rem; }
            """)
            # Switch the map to each station's WORST parameter. Averaged across parameters
            # every station is an A, which is the same flattening that made the README's
            # overview figure 61 identical green dots; the point of the index is the worst
            # sensor at a site, not the mean of its sensors.
            toggle = page.locator("[data-testid='stCheckbox'] input, input[type='checkbox']")
            if toggle.count():
                toggle.first.click(force=True)
                settled(page)
            page.wait_for_timeout(3000)          # WebGL map draws after the DOM settles
            OUT.parent.mkdir(parents=True, exist_ok=True)
            box = page.locator("[data-testid='stAppViewContainer']").bounding_box()
            clip = None
            if box:
                height = page.evaluate(
                    "document.querySelector(\"[data-testid='stAppViewContainer']\")"
                    ".scrollHeight")
                clip = {"x": box["x"], "y": box["y"], "width": box["width"],
                        "height": min(height, 1400)}
            page.screenshot(path=str(OUT), full_page=False, clip=clip)
            browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
    trim(OUT)
    print(f"wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / ".tools" / "playwright"))
    sys.exit(main())
