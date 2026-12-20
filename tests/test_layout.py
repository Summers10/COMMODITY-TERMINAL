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

                page.locator("#compare-toggle").get_by_role("button", name="10-yr avg", exact=True).click()
                page.wait_for_selector("#balance-sheet table thead th")
                avg = snap("10-yr avg")
                assert avg["top"] == canola["top"]
                assert avg["cols"] == canola["cols"]
                assert "10-yr avg" in avg["labels"]
                page.locator("#compare-toggle").get_by_role("button", name="Prior", exact=True).click()
                page.wait_for_selector("#balance-sheet table thead th")
                prior = snap("Prior")
                assert prior["top"] == canola["top"]
                assert prior["cols"] == canola["cols"]
                assert "Prior" in prior["labels"]
            finally:
                browser.close()
    finally:
        httpd.shutdown()


def test_world_scope_defaults_to_ex_china_and_keeps_a_saved_choice():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "return 'exchina'" in page
    assert "worldExChina = worldScopeSaved()==='exchina'" in page
    assert "localStorage.setItem('world-scope'" in page
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    httpd = _server()
    try:
        with sync_playwright() as playwright:
            browser = _launch(playwright)
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.add_init_script("sessionStorage.setItem('pw-ok','1')")
                page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/index.html", wait_until="domcontentloaded")
                page.evaluate("localStorage.clear()")
                page.reload(wait_until="networkidle")
                page.wait_for_selector("#balance-sheet table")

                def open_world(comm):
                    page.locator("#comm-toggle").get_by_role("button", name=comm, exact=True).click()
                    page.locator("#balance-toggle").get_by_role("button", name="World", exact=True).click()
                    page.wait_for_selector("#world-scope")

                def scope_state():
                    return page.evaluate(
                        """() => {
                          const title = document.querySelector('.bal-panel .panel-title').textContent.trim();
                          const active = document.querySelector('#world-scope .tbtn.active').textContent.trim();
                          const hdr = document.querySelector('.bal-panel > .panel-hdr').getBoundingClientRect().height;
                          const top = Math.round(document.querySelector('#balance-sheet table').getBoundingClientRect().top);
                          const calc = [...document.querySelectorAll('#balance-sheet td[title]')].some(td => td.title.startsWith('Calculated'));
                          return {title, active, hdr, top, calc, scroll: document.documentElement.scrollWidth};
                        }"""
                    )

                open_world("Wheat")
                first = scope_state()
                assert first["title"] == "World ex-China"
                assert first["active"] == "World ex-China"
                assert first["calc"] is True
                assert first["hdr"] == 40
                assert first["scroll"] <= 1280
                page.locator("#world-scope").get_by_role("button", name="World", exact=True).click()
                page.wait_for_selector("#balance-sheet table")
                full = scope_state()
                assert full["title"] == "World"
                assert full["top"] == first["top"]
                assert full["hdr"] == first["hdr"]
                page.locator("#world-scope").get_by_role("button", name="World ex-China", exact=True).click()
                page.wait_for_timeout(50)
                back = scope_state()
                assert back["title"] == "World ex-China"
                assert back["top"] == first["top"]
                open_world("Corn")
                corn = scope_state()
                assert corn["title"] == "World ex-China"
                assert corn["active"] == "World ex-China"
                page.evaluate("localStorage.setItem('world-scope','world')")
                page.reload(wait_until="networkidle")
                open_world("Soybeans")
                saved = scope_state()
                assert saved["title"] == "World"
                assert saved["active"] == "World"
                assert page.evaluate("() => localStorage.getItem('world-scope')") == "world"
            finally:
                browser.close()
    finally:
        httpd.shutdown()


def test_every_data_panel_header_has_an_as_of():
    """A data panel or section header shows a faint as-of tag from that report."""
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    httpd = _server()
    script = """() => {
      const missing = [];
      document.querySelectorAll('.panel-hdr, .sec-hdr').forEach(header => {
        const panel = header.closest('.panel') || header.parentElement;
        const blob = ((panel && panel.innerText) || '').slice(0, 180);
        if (/Loading/.test(blob)) return;
        const tagged = [...header.querySelectorAll('.asof, .sec-asof')].some(el => {
          return !el.closest('.is-off') && el.textContent.trim().length > 0;
        });
        if (!tagged) {
          const title = header.querySelector('.panel-title, .sec-title') || header;
          missing.push(title.textContent.trim().replace(/\\s+/g, ' ').slice(0, 80));
        }
      });
      return missing;
    }"""
    try:
        with sync_playwright() as playwright:
            browser = _launch(playwright)
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.add_init_script("sessionStorage.setItem('pw-ok','1')")
                page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/index.html", wait_until="domcontentloaded")
                page.evaluate("localStorage.clear()")
                page.reload(wait_until="networkidle")
                page.wait_for_timeout(400)
                missing = []
                names = page.locator("#comm-toggle button").evaluate_all("els => els.map(e => e.textContent.trim())")
                for i, name in enumerate(names):
                    page.locator("#comm-toggle button").nth(i).click()
                    page.wait_for_timeout(250)
                    missing.extend(f"{name}: {item}" for item in page.evaluate(script))
                page.locator("#comm-toggle").get_by_role("button", name="Wheat", exact=True).click()
                page.locator("#us-wheat-scope").get_by_role("button", name="By class", exact=True).click()
                page.wait_for_selector("#wheat-class-toggle")
                missing.extend(f"Wheat by class: {item}" for item in page.evaluate(script))
                for tab in ("CFTC REPORT", "DATA"):
                    page.locator("#page-tabs").get_by_role("button", name=tab, exact=True).click()
                    page.wait_for_timeout(400)
                    missing.extend(f"{tab}: {item}" for item in page.evaluate(script))
                assert missing == [], missing
                assert page.evaluate("() => document.documentElement.scrollWidth <= 1280")
            finally:
                browser.close()
    finally:
        httpd.shutdown()


def test_unit_toggle_sits_in_the_supply_and_demand_header():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    tools = page.split('id="usda-tools"', 1)[1].split('id="unit-toggle-hold"', 1)[0]
    assert "unit-toggle" not in tools
    assert 'id="comm-toggle"' in tools
    assert 'id="unit-toggle"' in page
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
                page.wait_for_selector("#balance-sheet .sec-hdr")
                placed = page.evaluate(
                    """() => {
                      const tools = document.getElementById('usda-tools');
                      const hdr = document.querySelector('#balance-sheet .sec-hdr');
                      const toggle = document.getElementById('unit-toggle');
                      const headers = [...document.querySelectorAll('#root .sec-hdr, #comm-exports .sec-hdr, #comm-weather .sec-hdr')];
                      return {
                        inTools: !!(tools && tools.contains(toggle)),
                        inHeader: !!(hdr && toggle && hdr.contains(toggle)),
                        hdrH: Math.round(hdr.getBoundingClientRect().height),
                        heights: headers.map(el => Math.round(el.getBoundingClientRect().height)),
                        scroll: document.documentElement.scrollWidth <= 1280
                      };
                    }"""
                )
                assert placed["inTools"] is False
                assert placed["inHeader"] is True
                assert placed["scroll"] is True
                assert placed["heights"]
                assert max(placed["heights"]) - min(placed["heights"]) <= 1
                page.locator("#unit-toggle").get_by_role("button", name="BU", exact=True).click()
                page.wait_for_selector("#balance-sheet .sec-hdr")
                assert page.evaluate("() => document.querySelector('#balance-sheet .sec-hdr').contains(document.getElementById('unit-toggle'))")
                assert page.evaluate("() => document.documentElement.scrollWidth <= 1280")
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
            display: getComputedStyle(el).display,
            height: Math.round(el.getBoundingClientRect().height)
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
                shown = {row["view"]: row for row in weather["views"]}
                assert shown["weather"]["display"] != "none"
                assert shown["conditions"]["display"] == "none"
                assert shown["conditions"]["height"] == 0
                page.locator("#wx-cond-toggle").get_by_role("button", name="Crop conditions", exact=True).click()
                cond = _wx_metrics(page)
                assert cond["active"] == "conditions"
                assert cond["hdr"] == weather["hdr"]
                shown = {row["view"]: row for row in cond["views"]}
                assert shown["conditions"]["display"] != "none"
                assert shown["weather"]["display"] == "none"
                assert shown["weather"]["height"] == 0
                # Each view sizes the panel to its own table. The 2px amber rule sits under the body.
                assert abs(cond["panel"] - (cond["hdr"] + shown["conditions"]["height"])) <= 2
                weather_shown = {row["view"]: row for row in weather["views"]}
                assert abs(weather["panel"] - (weather["hdr"] + weather_shown["weather"]["height"])) <= 2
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


def test_fundamentals_cftc_view_is_the_chart_and_panels_fit_content():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert 'id="cot-table"' not in page
    assert ".cal-cot-view.is-off{display:none}" in page
    assert ".wx-cond-view.is-off{display:none}" in page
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
                page.wait_for_selector(".cal-cot")
                page.evaluate("() => { try { localStorage.setItem('cal-cot:Wheat', 'calendar'); } catch (e) {} }")
                page.reload(wait_until="networkidle")
                page.wait_for_selector(".cal-cot")

                def metrics():
                    return page.evaluate(
                        """() => {
                          const panel = document.querySelector('.cal-cot');
                          const hdr = panel.querySelector('.panel-hdr');
                          const views = [...panel.querySelectorAll('.cal-cot-view')].map(el => ({
                            view: el.dataset.view,
                            display: getComputedStyle(el).display,
                            height: Math.round(el.getBoundingClientRect().height)
                          }));
                          const balance = document.querySelector('#balance-sheet');
                          return {
                            hdr: Math.round(hdr.getBoundingClientRect().height),
                            panel: Math.round(panel.getBoundingClientRect().height),
                            views,
                            table: !!panel.querySelector('#cot-table, table.cftc-table'),
                            chart: !!panel.querySelector('#cot-embed svg, #cot-embed .cftc-chart-name'),
                            gap: balance ? Math.round(balance.getBoundingClientRect().top - panel.getBoundingClientRect().bottom) : null,
                            scroll: document.documentElement.scrollWidth <= 1280
                          };
                        }"""
                    )

                calendar = metrics()
                assert calendar["hdr"] == 40
                assert calendar["scroll"] is True
                shown = {row["view"]: row for row in calendar["views"]}
                assert shown["calendar"]["display"] != "none"
                assert shown["cftc"]["display"] == "none"
                assert shown["cftc"]["height"] == 0
                page.locator("#cal-cot-toggle").get_by_role("button", name="CFTC COT", exact=True).click()
                page.wait_for_selector("#cot-embed .cftc-chart-name")
                cftc = metrics()
                assert cftc["hdr"] == 40
                assert cftc["table"] is False
                assert cftc["chart"] is True
                shown = {row["view"]: row for row in cftc["views"]}
                assert shown["cftc"]["display"] != "none"
                assert shown["calendar"]["display"] == "none"
                assert shown["calendar"]["height"] == 0
                assert cftc["scroll"] is True
                # The panel follows the visible view, so the two views need not share a height.
                assert calendar["panel"] != cftc["panel"] or shown["calendar"]["height"] == shown["cftc"]["height"]
                page.locator("button.page-tab[data-page=cftc]").click()
                page.wait_for_selector("#cftc-root table")
                assert page.locator("#cftc-root table").count() >= 1
            finally:
                browser.close()
    finally:
        httpd.shutdown()
