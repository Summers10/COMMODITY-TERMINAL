"""The COT print view is a plain table MJ can screenshot, with one chart underneath."""
from __future__ import annotations

import re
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
    assert ".cftc-print #cftc-chart{width:100%;max-width:100%;margin-top:18px}" in page
    assert 'html += `</tbody></table><div id="cftc-chart"></div></div>`' in page
    assert "function cftcPrintSelect(code){" in page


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
                page.wait_for_selector("#cftc-chart svg")
                info = page.evaluate(
                    """() => {
                      const box = document.querySelector('.cftc-print');
                      const table = box.querySelector('table');
                      const chart = document.querySelector('#cftc-chart');
                      const text = box.innerText;
                      const rect = table.getBoundingClientRect();
                      const chartRect = chart.getBoundingClientRect();
                      const vw = window.innerWidth;
                      return {
                        title: document.querySelector('.cftc-print-title').textContent,
                        sub: document.querySelector('.cftc-print-sub').textContent,
                        chart: !!chart && !!chart.querySelector('svg'),
                        chartInPrint: box.contains(chart),
                        chartButtons: chart.querySelectorAll('button, .toggle, .cftc-step, .cftc-mode, .cftc-years, .cftc-legend').length,
                        chartName: chart.querySelector('.cftc-chart-name') ? chart.querySelector('.cftc-chart-name').childNodes[0].textContent.trim() : '',
                        chartSub: chart.querySelector('.cftc-chart-name small') ? chart.querySelector('.cftc-chart-name small').textContent.trim() : '',
                        chartW: Math.round(chartRect.width),
                        chartLeft: chartRect.left,
                        chartAlign: Math.abs(chartRect.left - rect.left) <= 1 && Math.abs(chartRect.right - rect.right) <= 1,
                        clicks: document.querySelectorAll('#cftc-root tr.cftc-click').length,
                        printRows: document.querySelectorAll('.cftc-print-table tr.cftc-print-row').length,
                        selected: document.querySelectorAll('.cftc-print-table tr.cftc-sel, #cftc-root tr.cftc-sel').length,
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
                assert info["chart"] is True
                assert info["chartInPrint"] is True
                assert info["chartButtons"] == 0
                assert info["chartName"] == "Corn"
                assert info["chartSub"] == "Managed Money"
                assert info["chartW"] == info["tableW"]
                assert info["chartAlign"] is True
                assert info["clicks"] == 0
                assert info["printRows"] == 11
                assert info["selected"] == 0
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
                      const chart = document.querySelector('#cftc-chart');
                      const r = table.getBoundingClientRect();
                      const c = chart.getBoundingClientRect();
                      const vw = window.innerWidth;
                      return {
                        width: Math.round(r.width),
                        chartW: Math.round(c.width),
                        marginDelta: Math.abs(r.left - (vw - r.right)),
                        chartAlign: Math.abs(c.left - r.left) <= 1 && Math.abs(c.right - r.right) <= 1,
                        scroll: document.documentElement.scrollWidth > vw
                      };
                    }"""
                )
                assert printed["width"] <= 820
                assert printed["chartW"] == printed["width"]
                assert printed["chartAlign"] is True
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
                corn_style = page.evaluate(
                    """() => {
                      const row = [...document.querySelectorAll('.cftc-print-table tr.cftc-print-row')]
                        .find(tr => tr.querySelector('td').textContent.trim() === 'Corn');
                      const td = row.querySelector('td');
                      return {bg: getComputedStyle(td).backgroundColor, color: getComputedStyle(td).color, shadow: getComputedStyle(td).boxShadow};
                    }"""
                )
                page.locator(".cftc-print-table tr.cftc-print-row td:first-child", has_text=re.compile(r"^Soybeans$")).click()
                page.wait_for_function(
                    "() => document.querySelector('#cftc-chart .cftc-chart-name') && document.querySelector('#cftc-chart .cftc-chart-name').childNodes[0].textContent.trim() === 'Soybeans'"
                )
                clicked = page.evaluate(
                    """() => {
                      const rows = [...document.querySelectorAll('.cftc-print-table tr.cftc-print-row')];
                      const soy = rows.find(tr => tr.querySelector('td').textContent.trim() === 'Soybeans');
                      const corn = rows.find(tr => tr.querySelector('td').textContent.trim() === 'Corn');
                      const soyTd = soy.querySelector('td');
                      const cornTd = corn.querySelector('td');
                      return {
                        name: document.querySelector('#cftc-chart .cftc-chart-name').childNodes[0].textContent.trim(),
                        sub: document.querySelector('#cftc-chart .cftc-chart-name small').textContent.trim(),
                        buttons: document.querySelectorAll('#cftc-chart button, #cftc-chart .toggle, #cftc-chart .cftc-legend').length,
                        selected: document.querySelectorAll('.cftc-print-table .cftc-sel, #cftc-root .cftc-sel').length,
                        soyClass: soy.className,
                        soyBg: getComputedStyle(soyTd).backgroundColor,
                        soyColor: getComputedStyle(soyTd).color,
                        soyShadow: getComputedStyle(soyTd).boxShadow,
                        cornBg: getComputedStyle(cornTd).backgroundColor,
                        cornColor: getComputedStyle(cornTd).color
                      };
                    }"""
                )
                assert clicked["name"] == "Soybeans"
                assert clicked["sub"] == "Managed Money"
                assert clicked["buttons"] == 0
                assert clicked["selected"] == 0
                assert "cftc-sel" not in clicked["soyClass"]
                assert clicked["soyBg"] == corn_style["bg"]
                assert clicked["soyColor"] == corn_style["color"]
                assert clicked["soyShadow"] == corn_style["shadow"]
                assert clicked["soyBg"] == clicked["cornBg"]
                assert clicked["soyColor"] == clicked["cornColor"]
                page.locator("#cftc-print").click()
                page.wait_for_selector("#cftc-root table.cftc-table")
                page.wait_for_selector("#cftc-chart .cftc-legend")
                page.locator("#cftc-chart .cftc-mode[data-v=pct]").click()
                page.locator("#cftc-chart .cftc-years[data-v='5']").click()
                page.wait_for_selector("#cftc-chart svg")
                page.locator("#cftc-print").click()
                page.wait_for_selector("#cftc-chart svg")
                settings = page.evaluate(
                    """() => {
                      const chart = document.querySelector('#cftc-chart');
                      const labels = [...chart.querySelectorAll('svg text')].map(t => t.textContent);
                      return {
                        name: chart.querySelector('.cftc-chart-name').childNodes[0].textContent.trim(),
                        buttons: chart.querySelectorAll('button, .toggle, .cftc-legend').length,
                        pctAxis: labels.some(t => t.includes('%'))
                      };
                    }"""
                )
                assert settings["name"] == "Soybeans"
                assert settings["buttons"] == 0
                assert settings["pctAxis"] is True
                page.locator("#cftc-print").click()
                page.wait_for_selector("#cftc-root table.cftc-table")
                page.wait_for_selector("#cftc-chart .cftc-legend")
                page.locator("#cftc-root tr.cftc-click td:first-child", has_text=re.compile(r"^Soybeans$")).click()
                page.wait_for_selector("#cftc-root tr.cftc-sel")
                full = page.evaluate(
                    """() => {
                      const table = document.querySelector('#cftc-root table.cftc-table');
                      const root = document.querySelector('#cftc-root');
                      const sel = document.querySelector('#cftc-root tr.cftc-sel td');
                      return {
                        tableW: Math.round(table.getBoundingClientRect().width),
                        rootW: Math.round(root.getBoundingClientRect().width),
                        scroll: document.documentElement.scrollWidth > 1280,
                        selected: document.querySelector('#cftc-root tr.cftc-sel td').textContent.trim(),
                        highlight: sel ? getComputedStyle(sel).backgroundImage : '',
                        legend: document.querySelectorAll('#cftc-chart .cftc-legend').length,
                        steps: document.querySelectorAll('#cftc-chart .cftc-step').length
                      };
                    }"""
                )
                assert "Rough Rice" in page.locator("#cftc-root").inner_text()
                assert full["tableW"] > full["rootW"] * 0.9
                assert full["scroll"] is False
                assert full["selected"] == "Soybeans"
                assert "linear-gradient" in full["highlight"]
                assert full["legend"] == 1
                assert full["steps"] == 2
            finally:
                browser.close()
    finally:
        httpd.shutdown()
