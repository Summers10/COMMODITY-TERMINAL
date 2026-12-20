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
    assert "const CFTC_PRINT_SKIP_CODES = ['039601']" in page
    assert "id=\"cftc-print\"" in page
    assert ".cftc-print{width:820px;max-width:100%;margin-left:auto;margin-right:auto}" in page
    assert ".cftc-print-table{width:100%;max-width:100%;table-layout:fixed;border-collapse:collapse;margin-left:auto;margin-right:auto}" in page
    assert "@media print{" in page
    assert ".cftc-print-table th,.cftc-print-table td{padding:2px 3px" in page
    assert "fitColgroup([2.15,1.15,1.22,1.05,1.12,1.28,1.05])" in page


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
                      const rect = table.getBoundingClientRect();
                      const vw = window.innerWidth;
                      return {
                        title: document.querySelector('.cftc-print-title').textContent,
                        sub: document.querySelector('.cftc-print-sub').textContent,
                        chart: !!document.querySelector('#cftc-chart'),
                        clicks: document.querySelectorAll('#cftc-root tr.cftc-click').length,
                        coloured: document.querySelectorAll('#cftc-root .cftc-up, #cftc-root .cftc-dn, #cftc-root .cftc-extreme-hi').length,
                        heads: [...table.querySelectorAll('thead th')].map(th => th.textContent.trim()),
                        sections: [...box.querySelectorAll('.cftc-print-sec td')].map(td => td.textContent.trim()),
                        markets: [...table.querySelectorAll('tbody tr:not(.cftc-print-sec) td:first-child')].map(td => td.textContent.trim()),
                        scroll: document.documentElement.scrollWidth > 1280,
                        tableScroll: table.scrollWidth > table.clientWidth + 1,
                        tableW: Math.round(rect.width),
                        rootW: Math.round(document.querySelector('#cftc-root').getBoundingClientRect().width),
                        padX: getComputedStyle(table.querySelector('tbody tr:not(.cftc-print-sec) td')).paddingLeft,
                        headerOneLine: [...table.querySelectorAll('thead th')].every(th => th.getBoundingClientRect().height <= 22 && th.scrollWidth <= th.clientWidth + 1),
                        cellOneLine: [...table.querySelectorAll('td')].every(td => td.scrollWidth <= td.clientWidth + 1),
                        overlap: (() => {
                          const cells = [...table.querySelectorAll('thead th, tbody td')];
                          for (let i = 0; i < cells.length; i++) {
                            const a = cells[i].getBoundingClientRect();
                            for (let j = i + 1; j < cells.length; j++) {
                              const b = cells[j].getBoundingClientRect();
                              const sameRow = Math.abs(a.top - b.top) < 2;
                              if (sameRow && a.right > b.left + 0.5 && a.left < b.right - 0.5) return true;
                            }
                          }
                          return false;
                        })(),
                        hasCorn: text.includes('Corn') && text.includes('Soybeans') && text.includes('Live Cattle'),
                        hasSofts: text.includes('Cocoa') || text.includes('Crude Oil'),
                        leftMargin: rect.left,
                        rightMargin: vw - rect.right,
                        marginDelta: Math.abs(rect.left - (vw - rect.right)),
                        viewport: vw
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
                assert "Rough Rice" not in page.locator(".cftc-print").inner_text()
                assert "Rough Rice" not in info["markets"]
                assert info["markets"] == [
                    "Corn", "Wheat (Chicago SRW)", "Wheat (KC HRW)", "Wheat (Mpls Spring)",
                    "Canola", "Soybeans", "Soybean Oil", "Soybean Meal",
                    "Feeder Cattle", "Live Cattle", "Lean Hogs",
                ]
                assert info["hasSofts"] is False
                assert info["scroll"] is False
                assert info["tableScroll"] is False
                assert info["headerOneLine"] is True
                assert info["cellOneLine"] is True
                assert info["overlap"] is False
                assert info["padX"] == "3px"
                assert info["tableW"] <= 820
                assert info["tableW"] < info["rootW"] * 0.75
                assert info["viewport"] == 1280
                assert info["marginDelta"] <= 2
                assert info["leftMargin"] > 100
                page.emulate_media(media="print")
                printed = page.evaluate(
                    """() => {
                      const table = document.querySelector('.cftc-print-table');
                      const r = table.getBoundingClientRect();
                      const vw = window.innerWidth;
                      return {
                        width: Math.round(r.width),
                        marginDelta: Math.abs(r.left - (vw - r.right)),
                        scroll: document.documentElement.scrollWidth > vw
                      };
                    }"""
                )
                assert printed["width"] <= 820
                assert printed["marginDelta"] <= 2
                assert printed["scroll"] is False
                page.emulate_media(media="screen")
                page.locator('.global-theme-btn[data-t="dark"]').click()
                page.wait_for_function("() => document.body.classList.contains('dark')")
                page.wait_for_function(
                    "() => getComputedStyle(document.body).backgroundColor === 'rgb(17, 20, 24)'"
                )
                dark = page.evaluate(
                    """() => {
                      const table = document.querySelector('.cftc-print-table');
                      const r = table.getBoundingClientRect();
                      const vw = window.innerWidth;
                      return {
                        bg: getComputedStyle(document.body).backgroundColor,
                        cellBg: getComputedStyle(table.querySelector('td')).backgroundColor,
                        marginDelta: Math.abs(r.left - (vw - r.right)),
                        scroll: document.documentElement.scrollWidth > vw
                      };
                    }"""
                )
                assert dark["bg"] == "rgb(17, 20, 24)"
                assert dark["cellBg"] == "rgb(17, 20, 24)"
                assert dark["marginDelta"] <= 2
                assert dark["scroll"] is False
                page.locator('.global-theme-btn[data-t="light"]').click()
                page.wait_for_function("() => document.body.classList.contains('light')")
                page.wait_for_function(
                    "() => getComputedStyle(document.body).backgroundColor === 'rgb(255, 255, 255)'"
                )
                light = page.evaluate(
                    """() => {
                      const table = document.querySelector('.cftc-print-table');
                      const r = table.getBoundingClientRect();
                      const vw = window.innerWidth;
                      return {
                        bg: getComputedStyle(document.body).backgroundColor,
                        marginDelta: Math.abs(r.left - (vw - r.right)),
                        scroll: document.documentElement.scrollWidth > vw
                      };
                    }"""
                )
                assert light["bg"] == "rgb(255, 255, 255)"
                assert light["marginDelta"] <= 2
                assert light["scroll"] is False
                page.locator("#cftc-print").click()
                page.wait_for_selector("#cftc-root table.cftc-table")
                full = page.evaluate(
                    """() => {
                      const table = document.querySelector('#cftc-root table.cftc-table');
                      const root = document.querySelector('#cftc-root');
                      return {
                        tableW: Math.round(table.getBoundingClientRect().width),
                        rootW: Math.round(root.getBoundingClientRect().width),
                        scroll: document.documentElement.scrollWidth > 1280
                      };
                    }"""
                )
                assert "Rough Rice" in page.locator("#cftc-root").inner_text()
                assert full["tableW"] > full["rootW"] * 0.9
                assert full["scroll"] is False
            finally:
                browser.close()
    finally:
        httpd.shutdown()
