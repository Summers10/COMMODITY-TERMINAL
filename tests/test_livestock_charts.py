"""Livestock column charts scale the axis to the plotted readings."""
from __future__ import annotations

import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_livestock_charts_do_not_pin_the_axis_at_zero():
    js = (ROOT / "js" / "cattle.js").read_text(encoding="utf-8")
    assert "function cofAxis" in js
    assert "lo = Math.min(lo, 0)" not in js
    assert "yOf(0) - y1" not in js
    assert "yOf(lo) - y1" in js
    assert "Math.min(lo, 100)" in js


def _launch(playwright):
    import shutil

    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    attempts = []
    if chrome:
        attempts.append({"executable_path": chrome, "headless": True})
    attempts.append({"headless": True})
    last = None
    for kwargs in attempts:
        try:
            return playwright.chromium.launch(**kwargs)
        except Exception as exc:
            last = exc
    pytest.skip(f"Chromium is not installed for livestock chart tests: {last}")


def _ticks(page, chart_id):
    return page.evaluate(
        """(chartId) => {
          const svg = document.querySelector('#' + chartId + ' svg');
          if (!svg) return null;
          const labels = [...svg.querySelectorAll('text')]
            .filter(t => t.getAttribute('text-anchor') === 'end' && !t.getAttribute('transform'))
            .map(t => t.textContent.trim());
          const nums = labels.map(t => Number(String(t).replace(/,/g, ''))).filter(n => Number.isFinite(n));
          return {labels, nums, min: Math.min(...nums), max: Math.max(...nums)};
        }""",
        chart_id,
    )


def test_livestock_charts_autoscale_at_1280():
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as playwright:
            browser = _launch(playwright)
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.add_init_script("sessionStorage.setItem('pw-ok','1')")
                page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/index.html", wait_until="networkidle")
                page.locator("#comm-toggle").get_by_role("button", name="Livestock", exact=True).click()
                page.wait_for_selector("#cof-chart svg")
                page.wait_for_selector("#hogs-chart svg")

                cof_head = _ticks(page, "cof-chart")
                hogs_head = _ticks(page, "hogs-chart")
                assert cof_head and cof_head["min"] > 0, cof_head
                assert hogs_head and hogs_head["min"] > 0, hogs_head
                assert cof_head["min"] > 8000, cof_head
                assert hogs_head["min"] > 50000, hogs_head
                assert page.evaluate("() => document.documentElement.scrollWidth <= 1280")

                page.locator("#cof-unit").get_by_role("button", name="% year ago", exact=True).click()
                page.locator("#hogs-unit").get_by_role("button", name="% year ago", exact=True).click()
                cof_pct = _ticks(page, "cof-chart")
                hogs_pct = _ticks(page, "hogs-chart")
                assert cof_pct and 100 in cof_pct["nums"], cof_pct
                assert hogs_pct and 100 in hogs_pct["nums"], hogs_pct
                assert cof_pct["min"] < 100 < cof_pct["max"], cof_pct
                assert hogs_pct["min"] < 100 < hogs_pct["max"], hogs_pct
                assert page.evaluate("() => document.documentElement.scrollWidth <= 1280")
            finally:
                browser.close()
    finally:
        httpd.shutdown()
