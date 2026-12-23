"""Capture README screenshots of every page (dev tool, not needed to run the app).

Usage:
    pip install playwright
    streamlit run app.py --server.port 8501      # in another terminal
    python tools/take_screenshots.py [--out docs/screenshots] [--scheme light|dark] [--channel chrome]

Uses an installed Chrome/Edge via Playwright's channel option, so no browser
download is needed.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright

PAGES = [
    ("components", ""),
    ("baseline", "baseline"),
    ("cushion", "cushion"),
    ("funding-goal", "funding_goal"),
    ("compare", "compare"),
    ("notes", "notes"),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8501")
    ap.add_argument("--out", default="docs/screenshots")
    ap.add_argument("--scheme", default="light", choices=["light", "dark"])
    ap.add_argument("--channel", default="chrome")
    ap.add_argument("--height", type=int, default=1500)
    ap.add_argument("--only", nargs="*", help="page names to capture")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=args.channel)
        ctx = browser.new_context(viewport={"width": 1440, "height": args.height}, color_scheme=args.scheme,
                                  device_scale_factor=1)
        page = ctx.new_page()
        for name, path in PAGES:
            if args.only and name not in args.only:
                continue
            page.goto(f"{args.url}/{path}", wait_until="networkidle")
            page.wait_for_selector("[data-testid='stMainBlockContainer']", timeout=30_000)
            if name == "components":
                page.wait_for_selector("[data-testid='stDataFrame'] canvas", timeout=30_000)
            elif name != "notes":
                page.wait_for_selector(".js-plotly-plot", timeout=30_000)
            page.wait_for_timeout(5000)
            suffix = "" if args.scheme == "light" else "-dark"
            file = out / f"{name}{suffix}.png"
            page.screenshot(path=str(file))
            print("saved", file)
        browser.close()


if __name__ == "__main__":
    main()
