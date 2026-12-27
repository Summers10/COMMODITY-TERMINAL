"""Phone uses the desktop layout, with abbreviated figures and unchanged desktop formatting."""
from __future__ import annotations

import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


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
    pytest.skip(f"Chromium is not installed for phone layout tests: {last}")


def test_phone_css_and_js_drop_the_phone_only_redesign():
    css = (ROOT / "phone.css").read_text(encoding="utf-8")
    js = (ROOT / "phone.js").read_text(encoding="utf-8")
    assert "phone-wide" not in css
    assert "phone-scroll" not in css
    assert "border-radius: 999px" not in css
    assert "autoScrollBalance" not in js
    assert "phone-wide" not in js
    assert "stickSectionLabels" not in js
    assert "phoneAbbrevNumber" in js
    assert "data-phone-abbr" in js


def test_phone_abbreviation_rules():
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    httpd = _server()
    try:
        with sync_playwright() as playwright:
            browser = _launch(playwright)
            try:
                page = browser.new_page(viewport={"width": 390, "height": 844})
                page.add_init_script("sessionStorage.setItem('pw-ok','1')")
                page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/index.html", wait_until="networkidle")
                page.wait_for_function("() => typeof phoneAbbrevNumber === 'function'")
                rules = page.evaluate(
                    """() => ({
                      k: phoneAbbrevNumber('2,100'),
                      m: phoneAbbrevNumber('2,000,000'),
                      signed: phoneAbbrevNumber('-2,100'),
                      plus: phoneAbbrevNumber('+2,100'),
                      small: phoneAbbrevNumber('999'),
                      price: phoneAbbrevNumber('612.50'),
                      pct: phoneAbbrevNumber('12.5%'),
                      year: phoneAbbrevNumber('2026'),
                      date: phoneAbbrevNumber('27 Dec 2026'),
                      spread: phoneAbbrevNumber('-14.31')
                    })"""
                )
                assert rules["k"] == "2.1k"
                assert rules["m"] == "2.0m"
                assert rules["signed"] == "-2.1k"
                assert rules["plus"] == "+2.1k"
                assert rules["small"] == "999"
                assert rules["price"] == "612.50"
                assert rules["pct"] == "12.5%"
                assert rules["year"] == "2026"
                assert rules["date"] == "27 Dec 2026"
                assert rules["spread"] == "-14.31"
            finally:
                browser.close()
    finally:
        httpd.shutdown()


def test_phone_uses_desktop_structure_and_abbreviates_large_figures():
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    httpd = _server()
    try:
        with sync_playwright() as playwright:
            browser = _launch(playwright)
            try:
                page = browser.new_page(viewport={"width": 390, "height": 844})
                page.add_init_script("sessionStorage.setItem('pw-ok','1')")
                page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/index.html", wait_until="networkidle")
                page.wait_for_selector("#balance-sheet table.bal-table")
                page.wait_for_timeout(700)

                layout = page.evaluate(
                    """() => {
                      const bar = document.getElementById('comm-toggle');
                      const table = document.querySelector('#balance-sheet table.bal-table');
                      const first = table.querySelector('tbody td:first-child');
                      const headers = [...table.querySelectorAll('thead th')].map(th => th.textContent.trim());
                      const radius = getComputedStyle(bar.querySelector('.tbtn')).borderRadius;
                      return {
                        wrap: getComputedStyle(bar).flexWrap,
                        radius,
                        cols: headers.length,
                        headers,
                        sticky: getComputedStyle(first).position,
                        phoneWide: table.classList.contains('phone-wide'),
                        phoneScroll: !!table.closest('.phone-scroll'),
                        hostScroll: (table.closest('.tbl-wrap') || table.parentElement).scrollLeft,
                        font: parseFloat(getComputedStyle(table.querySelector('tbody td:nth-child(2)')).fontSize),
                        page: document.documentElement.scrollWidth
                      };
                    }"""
                )
                assert layout["wrap"] == "wrap"
                assert layout["radius"] in ("0px", "")
                assert layout["cols"] == 9
                assert layout["sticky"] != "sticky"
                assert layout["phoneWide"] is False
                assert layout["phoneScroll"] is False
                assert layout["hostScroll"] == 0
                assert layout["font"] >= 12
                assert layout["page"] <= 391

                abbreviated = page.evaluate(
                    """() => {
                      const cells = [...document.querySelectorAll('#balance-sheet td[data-phone-abbr]')];
                      return cells.slice(0, 8).map(td => ({
                        text: td.textContent.trim(),
                        full: td.getAttribute('data-phone-full'),
                        title: td.getAttribute('title') || ''
                      }));
                    }"""
                )
                assert abbreviated
                for cell in abbreviated:
                    assert cell["text"].endswith(("k", "m"))
                    assert "," in cell["full"] or abs(int(cell["full"].replace(",", "").replace("+", ""))) >= 1000
                    assert cell["full"] in cell["title"]
                    assert cell["text"] != cell["full"]

                page.locator("#balance-sheet").scroll_into_view_if_needed()
                page.wait_for_timeout(200)
                target = page.locator("#balance-sheet td[data-phone-abbr]").first
                full = target.get_attribute("data-phone-full")
                target.click()
                page.wait_for_selector(".phone-num-tip")
                assert full in page.locator(".phone-num-tip").inner_text()

                missing = page.evaluate(
                    """() => [...document.querySelectorAll('#balance-sheet .na')].slice(0, 3).map(el => ({
                      title: el.getAttribute('title'),
                      text: el.textContent.trim()
                    }))"""
                )
                for item in missing:
                    assert item["title"] == "Not available"
                    assert item["text"] == "—"

                page.locator("button.page-tab[data-page=spreads]").click()
                page.wait_for_selector("#spreads-root .spreads-curve")
                page.wait_for_timeout(500)
                spreads = page.evaluate(
                    """() => {
                      const table = document.querySelector('#spreads-root table.spreads-table');
                      const curve = document.querySelector('#spreads-root .spreads-curve');
                      const toggle = document.getElementById('spreads-toggle');
                      const tableBox = table.getBoundingClientRect();
                      const curveBox = curve.getBoundingClientRect();
                      const price = table.querySelector('tbody tr.spreads-row td:nth-child(2)');
                      return {
                        wrap: getComputedStyle(toggle).flexWrap,
                        radius: getComputedStyle(toggle.querySelector('.tbtn')).borderRadius,
                        stacked: curveBox.top >= tableBox.bottom - 2,
                        curveW: curveBox.width,
                        curveH: curveBox.height,
                        price: price ? price.textContent.trim() : '',
                        priceAbbr: price ? price.hasAttribute('data-phone-abbr') : false,
                        phoneWide: table.classList.contains('phone-wide'),
                        page: document.documentElement.scrollWidth
                      };
                    }"""
                )
                assert spreads["wrap"] == "wrap"
                assert spreads["radius"] in ("0px", "")
                assert spreads["stacked"] is True
                assert spreads["curveW"] <= 390
                assert spreads["curveH"] >= 240
                assert spreads["priceAbbr"] is False
                assert "k" not in spreads["price"] and "m" not in spreads["price"]
                assert spreads["phoneWide"] is False
                assert spreads["page"] <= 391

                page.locator("button.page-tab[data-page=cftc]").click()
                page.wait_for_selector("#cftc-root table.cftc-table")
                page.wait_for_timeout(600)
                cftc = page.evaluate(
                    """() => {
                      const table = document.querySelector('#cftc-root table.cftc-table');
                      const first = table.querySelector('tbody td:first-child');
                      const sample = [...table.querySelectorAll('td[data-phone-abbr]')].slice(0, 4).map(td => ({
                        text: td.textContent.trim(),
                        full: td.getAttribute('data-phone-full'),
                        title: td.getAttribute('title') || ''
                      }));
                      return {
                        cols: table.querySelectorAll('thead tr:last-child th').length + 1,
                        sticky: getComputedStyle(first).position,
                        phoneWide: table.classList.contains('phone-wide'),
                        font: parseFloat(getComputedStyle(table.querySelector('tbody td:nth-child(2)')).fontSize),
                        sample
                      };
                    }"""
                )
                assert cftc["cols"] == 13
                assert cftc["sticky"] != "sticky"
                assert cftc["phoneWide"] is False
                assert cftc["font"] >= 12
                assert cftc["sample"]
                for cell in cftc["sample"]:
                    assert cell["full"] in cell["title"]
                    if cell["full"].startswith("-"):
                        assert cell["text"].startswith("-")

                page.set_viewport_size({"width": 430, "height": 932})
                page.wait_for_timeout(400)
                assert page.evaluate("() => document.documentElement.scrollWidth") <= 431
                page.set_viewport_size({"width": 844, "height": 390})
                page.wait_for_timeout(400)
                land = page.evaluate(
                    """() => ({
                      page: document.documentElement.scrollWidth,
                      wrap: getComputedStyle(document.getElementById('spreads-toggle') || document.getElementById('comm-toggle')).flexWrap,
                      phoneWide: !!document.querySelector('table.phone-wide')
                    })"""
                )
                assert land["page"] <= 845
                assert land["phoneWide"] is False
            finally:
                browser.close()
    finally:
        httpd.shutdown()


def test_desktop_formatting_and_spreads_layout_stay_unchanged():
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    httpd = _server()
    try:
        with sync_playwright() as playwright:
            browser = _launch(playwright)
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.add_init_script("sessionStorage.setItem('pw-ok','1')")
                page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/index.html", wait_until="networkidle")
                page.wait_for_selector("#balance-sheet table.bal-table")
                page.wait_for_timeout(500)
                desk = page.evaluate(
                    """() => {
                      const table = document.querySelector('#balance-sheet table.bal-table');
                      const figures = [...table.querySelectorAll('tbody td')].map(td => td.textContent.trim()).filter(text => /\\d/.test(text));
                      return {
                        abbreviated: figures.some(text => /\\d\\.\\d[km]$/.test(text)),
                        comma: figures.some(text => /\\d,\\d{3}/.test(text)),
                        marked: document.querySelectorAll('[data-phone-abbr]').length,
                        wrap: getComputedStyle(document.getElementById('comm-toggle')).flexWrap,
                        scroll: document.documentElement.scrollWidth
                      };
                    }"""
                )
                assert desk["abbreviated"] is False
                assert desk["comma"] is True
                assert desk["marked"] == 0
                assert desk["wrap"] == "nowrap"
                assert desk["scroll"] <= 1280

                page.locator("button.page-tab[data-page=spreads]").click()
                page.wait_for_selector("#spreads-root .spreads-curve")
                page.wait_for_timeout(400)
                layout = page.evaluate(
                    """() => {
                      const split = document.querySelector('#spreads-root .spreads-split');
                      const table = document.querySelector('#spreads-root table.spreads-table');
                      const curve = document.querySelector('#spreads-root .spreads-curve');
                      const tableBox = table.getBoundingClientRect();
                      const curveBox = curve.getBoundingClientRect();
                      return {
                        display: getComputedStyle(split).display,
                        tableRight: tableBox.right,
                        curveLeft: curveBox.left,
                        curveW: Math.round(curveBox.width),
                        curveH: Math.round(curveBox.height),
                        phoneWide: table.classList.contains('phone-wide'),
                        marked: document.querySelectorAll('[data-phone-abbr]').length,
                        scroll: document.documentElement.scrollWidth
                      };
                    }"""
                )
                assert layout["curveLeft"] >= layout["tableRight"] - 2
                assert layout["curveW"] == 580
                assert layout["curveH"] == 345
                assert layout["phoneWide"] is False
                assert layout["marked"] == 0
                assert layout["scroll"] <= 1280
            finally:
                browser.close()
    finally:
        httpd.shutdown()
