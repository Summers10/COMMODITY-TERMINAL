"""The site has one desktop layout. Phone-specific assets and branches are gone."""
from __future__ import annotations

import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DESKTOP_WIDTH = 1280
SPREADS_SPLIT_MIN = 1100


def test_phone_layout_files_and_branches_are_removed():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    spreads = (ROOT / "js" / "spreads.js").read_text(encoding="utf-8")
    pages = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    assert not (ROOT / "phone.css").exists()
    assert not (ROOT / "phone.js").exists()
    assert "phone.css" not in page
    assert "phone.js" not in page
    assert "phone.css" not in pages
    assert "phone.js" not in pages
    assert "printPhone" not in page
    assert "calTipFromTap" not in page
    assert "showCalTipFromTap" not in page
    assert "SPREADS_PHONE" not in spreads
    assert "spreadsPhoneLayout" not in spreads
    assert "data-compact" not in spreads


def test_viewport_keeps_the_desktop_layout_width_and_allows_zoom():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    manifest = (ROOT / "manifest.webmanifest").read_text(encoding="utf-8")
    viewport = page.split('name="viewport"', 1)[1].split(">", 1)[0]
    assert f"width={DESKTOP_WIDTH}" in viewport
    assert "device-width" not in viewport
    assert "user-scalable=no" not in viewport.replace(" ", "")
    assert "maximum-scale=1" not in viewport.replace(" ", "")
    assert "manifest.webmanifest" in page
    assert '"display": "standalone"' in manifest
    assert "innerWidth >= 1100" in (ROOT / "js" / "spreads.js").read_text(encoding="utf-8")


def _server():
    handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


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
    pytest.skip(f"Chromium is not installed for layout tests: {last}")


def _iphone_context(playwright, browser):
    iphone = dict(playwright.devices["iPhone 13"])
    iphone.pop("default_browser_type", None)
    return browser.new_context(**iphone)


def _layout(page):
    return page.evaluate(
        """() => {
          const spreads = document.querySelector('#spreads-root');
          const split = document.querySelector('#spreads-root .spreads-split');
          const table = document.querySelector('#spreads-root table.spreads-table');
          const curve = document.querySelector('#spreads-root .spreads-curve');
          const tableBox = table && table.getBoundingClientRect();
          const curveBox = curve && curve.getBoundingClientRect();
          return {
            innerWidth: window.innerWidth,
            clientWidth: document.documentElement.clientWidth,
            mq1100: window.matchMedia('(min-width:1100px)').matches,
            splitOn: !!(spreads && spreads.classList.contains('spreads-split-on')),
            splitDisplay: split ? getComputedStyle(split).display : null,
            tableRight: tableBox ? tableBox.right : null,
            curveLeft: curveBox ? curveBox.left : null,
            curveWidth: curveBox ? curveBox.width : null,
            curveHeight: curveBox ? curveBox.height : null,
            rootWidth: document.querySelector('#root') && document.querySelector('#root').getBoundingClientRect().width,
          };
        }"""
    )


def test_iphone_viewport_renders_the_uncompressed_desktop_layout():
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    httpd = _server()
    try:
        with sync_playwright() as playwright:
            browser = _launch(playwright)
            try:
                context = _iphone_context(playwright, browser)
                page = context.new_page()
                page.add_init_script("sessionStorage.setItem('pw-ok','1')")
                page.goto(
                    f"http://127.0.0.1:{httpd.server_address[1]}/index.html",
                    wait_until="networkidle",
                )
                page.wait_for_selector("#balance-sheet table")
                fundamentals = _layout(page)
                assert fundamentals["innerWidth"] == DESKTOP_WIDTH
                assert fundamentals["clientWidth"] == DESKTOP_WIDTH
                assert fundamentals["mq1100"] is True
                assert fundamentals["rootWidth"] == DESKTOP_WIDTH
                assert page.locator("#comm-toggle .tbtn").count() >= 8
                assert page.locator("#balance-sheet table").bounding_box()["width"] > 900

                page.locator("button.page-tab[data-page=cftc]").click()
                page.wait_for_selector("#cftc-root table")
                cftc = _layout(page)
                assert cftc["innerWidth"] == DESKTOP_WIDTH
                assert page.locator("#cftc-root table").bounding_box()["width"] > 900

                page.locator("button.page-tab[data-page=spreads]").click()
                page.wait_for_selector("#spreads-root table")
                page.wait_for_function(
                    "() => document.getElementById('spreads-root').classList.contains('spreads-split-on')"
                )
                spreads = _layout(page)
                assert spreads["innerWidth"] >= SPREADS_SPLIT_MIN
                assert spreads["innerWidth"] == DESKTOP_WIDTH
                assert spreads["mq1100"] is True
                assert spreads["splitOn"] is True
                assert spreads["splitDisplay"] == "grid"
                assert spreads["curveLeft"] > spreads["tableRight"]
                assert abs(spreads["curveWidth"] - 580) <= 2
                assert abs(spreads["curveHeight"] - 345) <= 2

                page.locator("button.page-tab[data-page=summary]").click()
                page.wait_for_selector("#summary-root table")
                data = _layout(page)
                assert data["innerWidth"] == DESKTOP_WIDTH
                assert page.locator("#summary-root table").first.bounding_box()["width"] > 900
                context.close()

                desktop = browser.new_page(viewport={"width": DESKTOP_WIDTH, "height": 900})
                desktop.add_init_script("sessionStorage.setItem('pw-ok','1')")
                desktop.goto(
                    f"http://127.0.0.1:{httpd.server_address[1]}/index.html",
                    wait_until="networkidle",
                )
                desktop.locator("button.page-tab[data-page=spreads]").click()
                desktop.wait_for_selector("#spreads-root table")
                desktop.wait_for_function(
                    "() => document.getElementById('spreads-root').classList.contains('spreads-split-on')"
                )
                desk = _layout(desktop)
                assert desk["innerWidth"] == DESKTOP_WIDTH
                assert desk["splitOn"] is True
                assert desk["splitDisplay"] == "grid"
                assert abs(desk["curveWidth"] - 580) <= 2
            finally:
                browser.close()
    finally:
        httpd.shutdown()
