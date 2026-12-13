"""Balance sheets keep one column grid, and page headers keep one height."""
from __future__ import annotations

import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_balance_sheets_share_one_column_grid():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "const BALANCE_COL_W = [2.8, 1, 1, 1, 1, 1, 1, 1.15, 0.9]" in page
    assert page.count("balanceColgroup()") >= 4
    assert "padBalanceYears" in page
    # The wheat-by-class unit line is in the hover, not a second header row.
    assert "1000 MT, converted from the printed million bushels" in page
    assert 'panel-sub">${unit}' not in page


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


def _geometry(page):
    return page.evaluate(
        """() => {
          const table = document.querySelector('#balance-sheet table');
          const sheet = document.querySelector('#balance-sheet');
          if (!table || !sheet) return null;
          const top = Math.round(table.getBoundingClientRect().top + window.scrollY);
          const sheetTop = Math.round(sheet.getBoundingClientRect().top + window.scrollY);
          const cols = [...table.querySelectorAll('thead th')].map(th => Math.round(th.getBoundingClientRect().x));
          return {top, sheetTop, cols, labels: [...table.querySelectorAll('thead th')].map(th => th.textContent.trim())};
        }"""
    )


def test_balance_sheet_columns_and_table_top_do_not_move():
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
                page.wait_for_selector("#balance-sheet table")
                fund = page.locator("#topbar").bounding_box()
                page.locator("button.page-tab[data-page=cftc]").click()
                page.wait_for_selector("#cftc-topbar")
                cftc = page.locator("#cftc-topbar").bounding_box()
                assert fund["height"] == cftc["height"] == 48
                page.locator("button.page-tab[data-page=usda]").click()
                page.wait_for_selector("#balance-sheet table")

                def snap(label):
                    geo = _geometry(page)
                    assert geo and len(geo["cols"]) == 9, (label, geo)
                    return geo

                baseline = snap("World")
                for label in ("Exp.", "US", "Canada", "EU"):
                    page.locator("#balance-toggle").get_by_role("button", name=label, exact=True).click()
                    page.wait_for_selector("#balance-sheet table thead th")
                    geo = snap(label)
                    assert geo["top"] == baseline["top"], (label, geo["top"], baseline["top"])
                    assert geo["cols"] == baseline["cols"], (label, geo["cols"], baseline["cols"])
                    assert page.evaluate("() => document.documentElement.scrollWidth <= 1280")

                page.locator("#balance-toggle").get_by_role("button", name="US", exact=True).click()
                page.locator("#us-wheat-scope").get_by_role("button", name="By class", exact=True).click()
                page.wait_for_selector("#wheat-class-toggle")
                by_class = snap("By class")
                assert by_class["top"] == baseline["top"]
                assert by_class["cols"] == baseline["cols"]
                page.locator("#us-wheat-scope").get_by_role("button", name="All wheat", exact=True).click()
                back = snap("All wheat")
                assert back["top"] == baseline["top"]
                assert back["cols"] == baseline["cols"]

                page.locator("#comm-toggle").get_by_role("button", name="Canola", exact=True).click()
                page.wait_for_selector("#canada-source")
                canola = snap("Canola")
                page.locator("#canada-source").get_by_role("button", name="CGC", exact=True).click()
                page.wait_for_selector("#balance-sheet table thead th")
                cgc = snap("CGC")
                assert cgc["top"] == canola["top"]
                assert cgc["cols"] == canola["cols"]
                assert len(cgc["cols"]) == 9
                page.locator("#canada-source").get_by_role("button", name="USDA", exact=True).click()
                usda = snap("Canada USDA")
                assert usda["top"] == canola["top"]
                assert usda["cols"] == canola["cols"]
            finally:
                browser.close()
    finally:
        httpd.shutdown()


def test_commodity_selector_sticks_under_the_header():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "position:sticky;top:48px;z-index:9" in page
    assert "scroll-margin-top:calc(48px + var(--comm-bar, 0px))" in page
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
                page.wait_for_selector("#comm-toggle .tbtn")
                header = page.locator("#topbar").bounding_box()
                assert header["height"] == 48
                page.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
                page.wait_for_timeout(100)
                stuck = page.evaluate(
                    """() => {
                      const bar = document.getElementById('usda-tools');
                      const head = document.getElementById('topbar');
                      const hb = head.getBoundingClientRect();
                      const bb = bar.getBoundingClientRect();
                      const bg = getComputedStyle(bar).backgroundColor;
                      return {
                        headTop: Math.round(hb.top),
                        headBottom: Math.round(hb.bottom),
                        barTop: Math.round(bb.top),
                        z: getComputedStyle(bar).zIndex,
                        bg,
                        scroll: document.documentElement.scrollWidth <= document.documentElement.clientWidth
                      };
                    }"""
                )
                assert stuck["headTop"] == 0
                assert stuck["barTop"] == stuck["headBottom"]
                assert stuck["z"] == "9"
                assert stuck["bg"] not in ("rgba(0, 0, 0, 0)", "transparent")
                assert stuck["scroll"]
                page.locator("#comm-toggle").get_by_role("button", name="Canola", exact=True).click()
                page.wait_for_selector("#canada-source")
                placed = page.evaluate(
                    """() => {
                      const root = document.getElementById('root');
                      const bar = document.getElementById('usda-tools');
                      return {
                        rootTop: Math.round(root.getBoundingClientRect().top),
                        barBottom: Math.round(bar.getBoundingClientRect().bottom),
                        active: document.querySelector('#comm-toggle .tbtn.active').textContent.trim()
                      };
                    }"""
                )
                assert placed["active"] == "Canola"
                assert abs(placed["rootTop"] - placed["barBottom"]) <= 2
            finally:
                browser.close()
    finally:
        httpd.shutdown()


def _wx_metrics(page):
    return page.evaluate(
        """() => {
          const panel = document.querySelector('#comm-weather .wx-cond');
          const hdr = panel.querySelector('.panel-hdr');
          const views = [...panel.querySelectorAll('.wx-cond-view')].map(el => ({
            view: el.dataset.view,
            off: el.classList.contains('is-off'),
            visibility: getComputedStyle(el).visibility
          }));
          const cond = document.querySelector('#wx-cond-toggle [data-view="conditions"]');
          return {
            hdr: Math.round(hdr.getBoundingClientRect().height),
            panel: Math.round(panel.getBoundingClientRect().height),
            views,
            active: document.querySelector('#wx-cond-toggle .tbtn.active').dataset.view,
            disabled: cond.disabled,
            title: cond.getAttribute('title') || '',
            note: !!panel.querySelector('.wx-note,.page-footnote'),
            progressHdr: [...document.querySelectorAll('.sec-hdr')].some(el => /crop progress/i.test(el.textContent)),
            scroll: document.documentElement.scrollWidth <= document.documentElement.clientWidth
          };
        }"""
    )


def test_weather_and_crop_conditions_share_one_panel():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    desk = (ROOT / "js" / "desk.js").read_text(encoding="utf-8")
    assert "wx-cond:" in page
    assert "Crop conditions cover corn, soybeans, wheat, canola, and cotton." in desk
    assert "function renderProgress()" in desk
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    httpd = _server()
    try:
        with sync_playwright() as playwright:
            browser = _launch(playwright)
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.add_init_script("sessionStorage.setItem('pw-ok','1')")
                page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/index.html?comm=Corn", wait_until="networkidle")
                page.wait_for_selector("#comm-toggle .tbtn")
                page.locator("#comm-toggle").get_by_role("button", name="Corn", exact=True).click()
                page.wait_for_selector("#wx-cond-toggle [data-view='conditions']:not([disabled])")
                page.wait_for_selector("#comm-weather .weather-table")
                page.wait_for_selector("#comm-weather .cond-table", state="attached")
                weather = _wx_metrics(page)
                assert weather["active"] == "weather"
                assert weather["hdr"] == 40
                assert weather["disabled"] is False
                assert weather["note"] is False
                assert weather["progressHdr"] is False
                assert weather["scroll"] is True
                shown = {row["view"]: row["visibility"] for row in weather["views"]}
                assert shown["weather"] == "visible"
                assert shown["conditions"] == "hidden"
                page.locator("#wx-cond-toggle").get_by_role("button", name="Crop conditions", exact=True).click()
                cond = _wx_metrics(page)
                assert cond["active"] == "conditions"
                assert cond["hdr"] == weather["hdr"]
                assert cond["panel"] == weather["panel"]
                shown = {row["view"]: row["visibility"] for row in cond["views"]}
                assert shown["conditions"] == "visible"
                assert shown["weather"] == "hidden"
                assert cond["scroll"] is True
                assert page.evaluate("() => localStorage.getItem('wx-cond:Corn')") == "conditions"
                page.locator("#comm-toggle").get_by_role("button", name="Oats", exact=True).click()
                page.wait_for_selector("#wx-cond-toggle [data-view='conditions'][disabled]")
                oats = _wx_metrics(page)
                assert oats["active"] == "weather"
                assert oats["disabled"] is True
                assert "corn, soybeans, wheat, canola, and cotton" in oats["title"]
                assert oats["hdr"] == 40
                assert oats["scroll"] is True
                page.locator("#comm-toggle").get_by_role("button", name="Canola", exact=True).click()
                page.wait_for_selector("#wx-cond-toggle [data-view='conditions'][disabled]")
                canola = _wx_metrics(page)
                assert "Not available" in canola["title"]
                page.locator("#comm-toggle").get_by_role("button", name="Corn", exact=True).click()
                page.wait_for_selector("#wx-cond-toggle [data-view='conditions']:not([disabled])")
                remembered = _wx_metrics(page)
                assert remembered["active"] == "conditions"
            finally:
                browser.close()
    finally:
        httpd.shutdown()
