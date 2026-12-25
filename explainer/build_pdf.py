"""Render explainer/AirTrust_explained.html to a PDF.

    python explainer/build_pdf.py

Uses the chromium that playwright already installed under .tools/ (see
scripts/dashboard_screenshot.py), so there is no extra dependency and no LaTeX.
Chromium is the renderer the HTML was written against, so what it prints is what
a browser shows.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = Path(__file__).resolve().parent / "AirTrust_explained.html"
PDF = Path(__file__).resolve().parent / "AirTrust_explained.pdf"


def main() -> int:
    from playwright.sync_api import sync_playwright

    if not HTML.exists():
        print(f"missing {HTML}")
        return 1
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        # file:// so the <img src="figures/..."> paths resolve off disk.
        page.goto(HTML.as_uri(), wait_until="networkidle", timeout=60_000)
        page.emulate_media(media="print")
        page.pdf(path=str(PDF), format="A4", print_background=True,
                 margin={"top": "16mm", "bottom": "18mm", "left": "15mm", "right": "15mm"},
                 display_header_footer=True,
                 header_template="<div></div>",
                 footer_template=(
                     "<div style='width:100%;font-size:8px;color:#9b9b9b;"
                     "font-family:Segoe UI,Arial,sans-serif;padding:0 15mm;"
                     "display:flex;justify-content:space-between'>"
                     "<span>AirTrust — the whole project in plain words</span>"
                     "<span class='pageNumber'></span></div>"))
        browser.close()
    print(f"wrote {PDF} ({PDF.stat().st_size / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / ".tools" / "playwright"))
    sys.exit(main())
