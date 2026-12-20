"""The COT print view is a plain table MJ can screenshot."""
from __future__ import annotations

import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_print_view_is_wired_to_the_disaggregated_report():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "Commitments of Traders - Managed Money, Aggregated" in page
    assert "CFTC Disaggregated, futures and options combined." in page
    assert "const CFTC_PRINT_GROUPS = ['Grains','Oilseeds','Meats']" in page
    assert "id=\"cftc-print\"" in page


def test_print_view_is_compact_and_plain_at_1280():
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright
    import shutil

    handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    try:
        with sync_playwright() as playwright:
            try:
                kwargs = {"headless": True}
                if chrome:
                    kwargs["executable_path"] = chrome
                browser = playwright.chromium.launch(**kwargs)
            except Exception as exc:
                pytest.skip(f"Chromium is not installed: {exc}")
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.add_init_script("sessionStorage.setItem('pw-ok','1')")
                page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/index.html", wait_until="networkidle")
                page.locator("button.page-tab[data-page=cftc]").click()
                page.wait_for_selector("#cftc-root table")
                page.locator("#cftc-print").click()
                page.wait_for_selector(".cftc-print-title")
                info = page.evaluate(
                    """() => {
                      const box = document.querySelector('.cftc-print');
                      const table = box.querySelector('table');
                      const text = box.innerText;
                      return {
                        title: document.querySelector('.cftc-print-title').textContent,
                        sub: document.querySelector('.cftc-print-sub').textContent,
                        chart: !!document.querySelector('#cftc-chart'),
                        clicks: document.querySelectorAll('#cftc-root tr.cftc-click').length,
                        coloured: document.querySelectorAll('#cftc-root .cftc-up, #cftc-root .cftc-dn, #cftc-root .cftc-extreme-hi').length,
                        heads: [...table.querySelectorAll('thead th')].map(th => th.textContent.trim()),
                        sections: [...box.querySelectorAll('.cftc-print-sec td')].map(td => td.textContent.trim()),
                        scroll: document.documentElement.scrollWidth > 1280,
                        tableScroll: table.scrollWidth > table.clientWidth + 1,
                        hasCorn: text.includes('Corn') && text.includes('Soybeans') && text.includes('Live Cattle'),
                        hasSofts: text.includes('Cocoa') || text.includes('Crude Oil')
                      };
                    }"""
                )
                assert info["title"] == "Commitments of Traders - Managed Money, Aggregated"
                assert info["sub"].startswith("CFTC Disaggregated, futures and options combined. As of ")
                assert info["chart"] is False
                assert info["clicks"] == 0
                assert info["coloured"] == 0
                assert info["heads"] == ["Market", "Net position", "Change in net", "Gross long", "Gross short", "Open interest", "OI change"]
                assert info["sections"] == ["Grains", "Oilseeds", "Meats"]
                assert info["hasCorn"] is True
                assert "Rough Rice" in page.locator(".cftc-print").inner_text()
                assert info["hasSofts"] is False
                assert info["scroll"] is False
                assert info["tableScroll"] is False
            finally:
                browser.close()
    finally:
        httpd.shutdown()
