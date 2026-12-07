"""Screenshot every tab of the market-monitor dashboard and report charts that fail to render.

Logs in with SUPERSET_ADMIN_USER / SUPERSET_ADMIN_PASSWORD from the environment (the same
values as .env) and writes one PNG per tab to docs/images/dashboard/. Exits non-zero if a chart
shows an error, so it doubles as a smoke test of the running dashboard.

Run (Superset must be up):
    set -a; . ./.env; set +a
    uv run --with playwright==1.59.0 python dashboards/superset/capture.py
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

BASE = os.environ.get("SUPERSET_URL", "http://127.0.0.1:8088")
SLUG = "market-monitor"
OUT = Path(os.environ.get("CAPTURE_DIR", "docs/images/dashboard"))
TABS = ["Market overview", "Neighbourhoods", "Supply & demand", "Data quality & lineage"]
WIDTH = 1600


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def wait_for_charts(page: Page) -> None:
    """Wait until no chart in the visible tab is still loading."""
    page.wait_for_timeout(1500)
    page.wait_for_function(
        """() => !document.querySelector('.dashboard-content .loading, '
                + '.dashboard-content [aria-label="Loading"]')""",
        timeout=60_000,
    )
    page.wait_for_timeout(2500)  # chart animations


def chart_errors(page: Page) -> list[str]:
    return page.eval_on_selector_all(
        ".dashboard-content [role='tabpanel']:not([aria-hidden='true']) "
        ".ant-alert-error, .dashboard-content [data-test='chart-error']",
        "els => els.map(e => e.innerText.trim()).filter(Boolean)",
    )


def main() -> int:
    user = os.environ.get("SUPERSET_ADMIN_USER", "admin")
    password = os.environ.get("SUPERSET_ADMIN_PASSWORD")
    if not password:
        print("SUPERSET_ADMIN_PASSWORD is not set: run 'set -a; . ./.env; set +a'", file=sys.stderr)
        return 2
    OUT.mkdir(parents=True, exist_ok=True)
    failures = 0
    with sync_playwright() as pw:
        # CHROMIUM_PATH lets you reuse a browser already on disk instead of `playwright install`.
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None)
        page = browser.new_page(viewport={"width": WIDTH, "height": 1000}, device_scale_factor=1)
        page.goto(f"{BASE}/login/")
        page.fill("input[name='username'], #username", user)
        page.fill("input[name='password'], #password", password)
        page.keyboard.press("Enter")
        page.wait_for_url(re.compile(r".*/superset/welcome.*|.*/dashboard/list.*"), timeout=30_000)

        page.goto(f"{BASE}/superset/dashboard/{SLUG}/?standalone=1")
        page.wait_for_selector(".dashboard-content", timeout=60_000)
        for tab in TABS:
            page.get_by_role("tab", name=tab).click()
            wait_for_charts(page)
            errors = chart_errors(page)
            for error in errors:
                print(f"[error] {tab}: {error[:200]}")
            failures += len(errors)
            path = OUT / f"{slug(tab)}.png"
            page.screenshot(path=str(path), full_page=True)
            print(f"[ok] {tab:24} -> {path}  ({len(errors)} chart errors)")
        browser.close()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
