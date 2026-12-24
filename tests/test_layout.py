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
                page.locator("button.page-tab[data-page=spreads]").click()
                page.wait_for_selector("#spreads-topbar")
                spreads = page.locator("#spreads-topbar").bounding_box()
                page.locator("button.page-tab[data-page=summary]").click()
                page.wait_for_selector("#summary-topbar")
                data = page.locator("#summary-topbar").bounding_box()
                assert fund["height"] == cftc["height"] == data["height"] == 48
                assert spreads["height"] >= 48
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
                for tab in ("Positioning", "SPREADS", "DATA"):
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
    top = page.split('id="topbar"', 1)[1].split('id="unit-toggle-hold"', 1)[0]
    assert "unit-toggle" not in top
    assert 'id="comm-toggle"' in top
    assert 'id="unit-toggle"' in page
    assert 'id="usda-tools"' not in page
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
                      const top = document.getElementById('topbar');
                      const hdr = document.querySelector('#balance-sheet .sec-hdr');
                      const toggle = document.getElementById('unit-toggle');
                      const headers = [...document.querySelectorAll('#root .sec-hdr, #comm-exports .sec-hdr, #comm-weather .sec-hdr')];
                      return {
                        inTools: !!(top && top.contains(toggle)),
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


def test_commodity_selector_sits_in_the_fundamentals_header():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert 'id="usda-tools"' not in page
    assert "scroll-margin-top:48px" in page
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
                page.evaluate("() => setGlobalTheme('dark')")

                def header_fit():
                    return page.evaluate(
                        """() => {
                          const head = document.getElementById('topbar');
                          const title = head.querySelector('h1');
                          const toggle = document.getElementById('comm-toggle');
                          const meta = document.getElementById('meta');
                          const buttons = [...toggle.querySelectorAll('.tbtn')];
                          const hb = head.getBoundingClientRect();
                          const tb = title.getBoundingClientRect();
                          const gb = toggle.getBoundingClientRect();
                          const mb = meta.getBoundingClientRect();
                          const first = buttons[0].getBoundingClientRect();
                          const last = buttons[buttons.length - 1].getBoundingClientRect();
                          return {
                            inHeader: head.contains(toggle),
                            labels: buttons.map(b => b.textContent.trim()),
                            barH: Math.round(hb.height),
                            btnH: Math.round(first.height),
                            wrap: buttons.some(b => Math.abs(b.getBoundingClientRect().top - first.top) > 1),
                            titleRight: tb.right,
                            toggleLeft: gb.left,
                            toggleRight: gb.right,
                            metaLeft: mb.left,
                            lastRight: last.right,
                            metaRight: mb.right,
                            metaText: meta.textContent.trim(),
                            metaClipped: meta.scrollWidth > meta.clientWidth + 1,
                            overflow: head.scrollWidth > head.clientWidth + 1,
                            scroll: document.documentElement.scrollWidth <= 1280,
                            rootTop: Math.round(document.getElementById('root').getBoundingClientRect().top),
                            active: document.querySelector('#comm-toggle .tbtn.active').textContent.trim()
                          };
                        }"""
                    )

                fit = header_fit()
                assert fit["inHeader"] is True
                assert fit["labels"] == ["Wheat", "Corn", "Soybeans", "Canola", "Oats", "Meal", "Vegoils", "Cotton", "Coffee", "Sugar", "Energy", "Livestock"]
                assert fit["barH"] == 48
                assert fit["btnH"] >= 32
                assert fit["wrap"] is False
                assert fit["toggleLeft"] >= fit["titleRight"] + 8
                assert fit["metaLeft"] >= fit["toggleRight"] + 8
                assert fit["metaRight"] <= 1280
                assert fit["lastRight"] <= fit["metaLeft"]
                assert fit["metaText"].startswith("USDA PSD and WASDE")
                assert fit["metaClipped"] is False
                assert fit["overflow"] is False
                assert fit["scroll"] is True

                header = page.locator("#topbar").bounding_box()
                assert header["height"] == 48
                page.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
                page.wait_for_timeout(100)
                stuck = page.evaluate(
                    """() => {
                      const head = document.getElementById('topbar');
                      const hb = head.getBoundingClientRect();
                      const bg = getComputedStyle(head).backgroundColor;
                      return {
                        headTop: Math.round(hb.top),
                        z: getComputedStyle(head).zIndex,
                        bg,
                        inHeader: head.contains(document.getElementById('comm-toggle')),
                        scroll: document.documentElement.scrollWidth <= document.documentElement.clientWidth
                      };
                    }"""
                )
                assert stuck["headTop"] == 0
                assert stuck["z"] == "10"
                assert stuck["bg"] not in ("rgba(0, 0, 0, 0)", "transparent")
                assert stuck["inHeader"] is True
                assert stuck["scroll"]

                page.evaluate("() => window.scrollTo(0, 0)")
                page.wait_for_timeout(50)
                wheat = header_fit()
                page.locator("#comm-toggle").get_by_role("button", name="Canola", exact=True).click()
                page.wait_for_selector("#canada-source")
                canola = header_fit()
                assert canola["active"] == "Canola"
                assert canola["barH"] == wheat["barH"]
                assert canola["btnH"] == wheat["btnH"]
                assert canola["wrap"] is False
                assert canola["scroll"] is True
                page.locator("#comm-toggle").get_by_role("button", name="Livestock", exact=True).click()
                page.wait_for_timeout(200)
                livestock = header_fit()
                assert livestock["active"] == "Livestock"
                assert livestock["barH"] == wheat["barH"]
                assert livestock["wrap"] is False
                assert livestock["scroll"] is True
            finally:
                browser.close()
    finally:
        httpd.shutdown()


def _cal_cot_metrics(page):
    return page.evaluate(
        """() => {
          const panel = document.querySelector('.cal-cot');
          const hdr = panel.querySelector('.panel-hdr');
          const views = [...panel.querySelectorAll('.cal-cot-view')].map(el => ({
            view: el.dataset.view,
            off: el.classList.contains('is-off'),
            display: getComputedStyle(el).display,
            height: Math.round(el.getBoundingClientRect().height)
          }));
          const weatherBtn = document.querySelector('#cal-cot-toggle [data-view="weather"]');
          const weatherTable = document.querySelector('.weather-table, .cal-cot .weather-table');
          const title = panel.querySelector('.cftc-chart-title');
          const mode = panel.querySelector('.cftc-mode') && panel.querySelector('.cftc-mode').closest('.toggle');
          const name = panel.querySelector('.cftc-chart-name');
          const sub = name && name.querySelector('small');
          const overlap = (a, b) => {
            if(!a || !b) return false;
            const ar = a.getBoundingClientRect(), br = b.getBoundingClientRect();
            return !(ar.right <= br.left + 1 || br.right <= ar.left + 1 || ar.bottom <= br.top + 1 || br.bottom <= ar.top + 1);
          };
          const balance = document.querySelector('#balance-sheet');
          return {
            hdr: Math.round(hdr.getBoundingClientRect().height),
            panel: Math.round(panel.getBoundingClientRect().height),
            views,
            active: document.querySelector('#cal-cot-toggle .tbtn.active').dataset.view,
            weatherDisabled: weatherBtn ? weatherBtn.disabled : null,
            weatherTitle: weatherBtn ? (weatherBtn.getAttribute('title') || '') : '',
            weatherButton: !!weatherBtn,
            weatherTable: !!weatherTable,
            standaloneWeather: !!document.querySelector('#comm-weather, .wx-cond, #wx-cond-toggle'),
            cropConditions: [...document.querySelectorAll('button,.panel-title,.sec-hdr')].some(el => /crop conditions/i.test(el.textContent)),
            table: !!panel.querySelector('#cot-table, table.cftc-table'),
            chart: !!panel.querySelector('#cot-embed svg, #cot-embed .cftc-chart-name'),
            legend: !!panel.querySelector('#cot-embed .cftc-legend'),
            name: name ? name.textContent.trim() : '',
            titleOverflow: !!(name && (name.scrollWidth > name.clientWidth + 1 || (sub && sub.getBoundingClientRect().right > name.getBoundingClientRect().right + 1))),
            overlap: overlap(title, mode) || overlap(name, mode) || overlap(sub, mode),
            headerGap: (title && mode) ? Math.round(mode.getBoundingClientRect().left - title.getBoundingClientRect().right) : null,
            gap: balance ? Math.round(balance.getBoundingClientRect().top - panel.getBoundingClientRect().bottom) : null,
            scroll: document.documentElement.scrollWidth <= document.documentElement.clientWidth
          };
        }"""
    )


def test_fundamentals_panel_has_no_weather_view():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    desk = (ROOT / "js" / "desk.js").read_text(encoding="utf-8")
    assert "Crop conditions" not in page
    assert "wx-cond" not in page
    assert 'id="comm-weather"' not in page
    assert "weather-table" not in page
    assert 'data-view="weather"' not in page
    assert ">Weather</button>" not in page
    assert "function buildWeatherTable" not in page
    assert "cropConditionsBundle" not in desk
    assert "function renderProgress()" not in desk
    assert "crop_progress.json" not in desk
    assert "yield_model.json" not in desk
    assert "js/pace.js" not in page
    assert "js/pace_view.js" not in page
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
                page.locator("#comm-toggle").get_by_role("button", name="Corn", exact=True).click()
                page.wait_for_selector(".cal-cot")
                corn = _cal_cot_metrics(page)
                assert corn["active"] == "calendar"
                assert corn["hdr"] == 40
                assert corn["weatherButton"] is False
                assert corn["weatherTable"] is False
                assert corn["standaloneWeather"] is False
                assert corn["cropConditions"] is False
                assert corn["scroll"] is True
                shown = {row["view"]: row for row in corn["views"]}
                assert "weather" not in shown
                assert shown["calendar"]["display"] != "none"
                assert shown["cftc"]["display"] == "none"
                page.locator("#comm-toggle").get_by_role("button", name="Energy", exact=True).click()
                page.wait_for_selector(".cal-cot")
                energy = _cal_cot_metrics(page)
                assert energy["weatherButton"] is False
                assert energy["weatherTable"] is False
                assert energy["hdr"] == 40
                assert energy["scroll"] is True
                page.locator("#comm-toggle").get_by_role("button", name="Corn", exact=True).click()
                page.wait_for_selector(".cal-cot .cal-table")
                switched = _cal_cot_metrics(page)
                assert switched["active"] == "calendar"
                assert switched["weatherButton"] is False
            finally:
                browser.close()
    finally:
        httpd.shutdown()


def test_fundamentals_cftc_view_is_the_chart_and_panels_fit_content():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert 'id="cot-table"' not in page
    assert ".cal-cot-view.is-off{display:none}" in page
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

                calendar = _cal_cot_metrics(page)
                assert calendar["hdr"] == 40
                assert calendar["scroll"] is True
                shown = {row["view"]: row for row in calendar["views"]}
                assert shown["calendar"]["display"] != "none"
                assert shown["cftc"]["display"] == "none"
                assert "weather" not in shown
                assert shown["cftc"]["height"] == 0
                page.locator("#cal-cot-toggle").get_by_role("button", name="CFTC COT", exact=True).click()
                page.wait_for_selector("#cot-embed .cftc-chart-name")
                cftc = _cal_cot_metrics(page)
                assert cftc["hdr"] == 40
                assert cftc["table"] is False
                assert cftc["chart"] is True
                assert cftc["legend"] is False
                assert cftc["overlap"] is False
                assert cftc["titleOverflow"] is False
                assert cftc["headerGap"] is None or cftc["headerGap"] >= 8
                shown = {row["view"]: row for row in cftc["views"]}
                assert shown["cftc"]["display"] != "none"
                assert shown["calendar"]["display"] == "none"
                assert "weather" not in shown
                assert shown["calendar"]["height"] == 0
                assert cftc["scroll"] is True
                # The panel follows the visible view, so the views need not share a height.
                assert calendar["panel"] != cftc["panel"] or shown["calendar"]["height"] == shown["cftc"]["height"]
                page.locator("#cot-embed .cftc-step").nth(1).click()
                page.wait_for_selector("#cot-embed .cftc-chart-name")
                stepped = _cal_cot_metrics(page)
                assert "Wheat" in stepped["name"]
                assert stepped["overlap"] is False
                assert stepped["titleOverflow"] is False
                assert stepped["headerGap"] is None or stepped["headerGap"] >= 8
                page.locator("#comm-toggle").get_by_role("button", name="Energy", exact=True).click()
                page.locator("#cal-cot-toggle").get_by_role("button", name="CFTC COT", exact=True).click()
                page.wait_for_selector("#cot-embed .cftc-chart-name")
                energy = _cal_cot_metrics(page)
                assert energy["overlap"] is False
                assert energy["titleOverflow"] is False
                assert energy["legend"] is False
                assert energy["scroll"] is True
                page.set_viewport_size({"width": 768, "height": 900})
                page.wait_for_timeout(100)
                narrow = _cal_cot_metrics(page)
                assert narrow["overlap"] is False
                page.locator("button.page-tab[data-page=cftc]").click()
                page.wait_for_selector("#cftc-root table")
                assert page.locator("#cftc-root table").count() >= 1
                page.wait_for_selector("#cftc-chart .cftc-legend")
                assert page.locator("#cftc-chart .cftc-legend").count() == 1
            finally:
                browser.close()
    finally:
        httpd.shutdown()


CROP_CALENDAR_COMMS = (
    ("Wheat", "Wheat"),
    ("Corn", "Corn"),
    ("Soybeans", "Soybeans"),
    ("Canola", "Rapeseed/Canola"),
    ("Cotton", "Cotton"),
    ("Coffee", "Coffee"),
    ("Sugar", "Sugar"),
)
NO_CROP_CALENDAR_DEFAULTS = {
    "Meal": ("calendar", "Seasonal"),
    "Vegoils": ("calendar", "Seasonal"),
    "Energy": ("cftc", "CFTC COT"),
    "Livestock": ("calendar", "Seasonal"),
}


def _fundamentals_tab(page):
    return page.evaluate(
        """() => {
          const buttons = [...document.querySelectorAll('#cal-cot-toggle .tbtn')];
          const active = document.querySelector('#cal-cot-toggle .tbtn.active');
          return {
            active: active ? active.dataset.view : null,
            label: active ? active.textContent.trim() : '',
            labels: buttons.map(b => b.textContent.trim()),
            weatherActive: !!(active && active.dataset.view === 'weather'),
            weatherButton: buttons.some(b => b.dataset.view === 'weather' || b.textContent.trim() === 'Weather'),
            weatherTable: !!document.querySelector('.weather-table'),
            calendarVisible: (() => {
              const view = document.querySelector('.cal-cot-view[data-view="calendar"]');
              return !!(view && getComputedStyle(view).display !== 'none');
            })(),
            weatherVisible: (() => {
              const view = document.querySelector('.cal-cot-view[data-view="weather"]');
              return !!(view && getComputedStyle(view).display !== 'none');
            })()
          };
        }"""
    )


def test_crop_calendar_is_the_default_fundamentals_tab():
    page_src = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "localStorage.getItem('cal-cot:'" in page_src
    assert "==='weather'" in page_src
    assert "localStorage.setItem('cal-cot:'" not in page_src
    assert "function commodityHasCropCalendar" in page_src
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    httpd = _server()
    try:
        with sync_playwright() as playwright:
            browser = _launch(playwright)
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.add_init_script(
                    """
                    sessionStorage.setItem('pw-ok','1');
                    for (const comm of ['Wheat','Corn','Soybeans','Rapeseed/Canola','Cotton','Coffee','Sugar','Meal','Vegoils','Energy','Cattle']) {
                      localStorage.setItem('cal-cot:'+comm, 'weather');
                    }
                    """
                )
                page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/index.html", wait_until="networkidle")
                page.wait_for_selector(".cal-cot")

                wheat = _fundamentals_tab(page)
                assert wheat["labels"] == ["Crop calendar", "CFTC COT", "Spreads"]
                assert wheat["active"] == "calendar"
                assert wheat["label"] == "Crop calendar"
                assert wheat["weatherActive"] is False
                assert wheat["weatherButton"] is False
                assert wheat["weatherTable"] is False
                assert wheat["calendarVisible"] is True
                assert wheat["weatherVisible"] is False

                for label, _comm in CROP_CALENDAR_COMMS:
                    page.locator("#comm-toggle").get_by_role("button", name=label, exact=True).click()
                    page.wait_for_selector(".cal-cot")
                    tab = _fundamentals_tab(page)
                    assert tab["labels"] == ["Crop calendar", "CFTC COT", "Spreads"], label
                    assert tab["active"] == "calendar", label
                    assert tab["label"] == "Crop calendar", label
                    assert tab["weatherActive"] is False, label
                    assert tab["weatherButton"] is False, label
                    assert tab["weatherTable"] is False, label
                    assert tab["calendarVisible"] is True, label
                    assert tab["weatherVisible"] is False, label

                page.locator("#comm-toggle").get_by_role("button", name="Corn", exact=True).click()
                page.wait_for_selector(".cal-cot")
                page.locator("#cal-cot-toggle").get_by_role("button", name="CFTC COT", exact=True).click()
                page.wait_for_selector("#cot-embed .cftc-chart-name")
                assert _fundamentals_tab(page)["active"] == "cftc"

                page.locator("#comm-toggle").get_by_role("button", name="Soybeans", exact=True).click()
                page.wait_for_selector(".cal-cot")
                soy = _fundamentals_tab(page)
                assert soy["active"] == "calendar"
                assert soy["label"] == "Crop calendar"
                assert soy["weatherActive"] is False
                assert soy["weatherButton"] is False

                page.locator("#comm-toggle").get_by_role("button", name="Canola", exact=True).click()
                page.wait_for_selector(".cal-cot")
                canola = _fundamentals_tab(page)
                assert canola["active"] == "calendar"
                assert canola["weatherActive"] is False
                assert canola["weatherButton"] is False

                page.locator("#comm-toggle").get_by_role("button", name="Corn", exact=True).click()
                page.wait_for_selector(".cal-cot")
                corn_back = _fundamentals_tab(page)
                assert corn_back["active"] == "calendar"
                assert corn_back["label"] == "Crop calendar"
                assert corn_back["weatherActive"] is False

                page.reload(wait_until="networkidle")
                page.wait_for_selector(".cal-cot")
                page.locator("#comm-toggle").get_by_role("button", name="Corn", exact=True).click()
                page.wait_for_selector(".cal-cot")
                corn_reload = _fundamentals_tab(page)
                assert corn_reload["active"] == "calendar"
                assert corn_reload["weatherActive"] is False
                assert corn_reload["weatherButton"] is False

                for label, (view, tab_label) in NO_CROP_CALENDAR_DEFAULTS.items():
                    page.locator("#comm-toggle").get_by_role("button", name=label, exact=True).click()
                    page.wait_for_selector(".cal-cot")
                    tab = _fundamentals_tab(page)
                    assert tab["active"] == view, label
                    assert tab["label"] == tab_label, label
                    assert tab["weatherActive"] is False, label
                    assert tab["weatherButton"] is False, label
                    assert "Weather" not in tab["labels"], label
            finally:
                browser.close()
    finally:
        httpd.shutdown()
