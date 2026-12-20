"""The exports tables have to draw rows, including after a stored toggle that does not belong on the page."""
from __future__ import annotations

import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_export_views_fall_back_and_report_a_draw_error():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    desk = (ROOT / "js" / "desk.js").read_text(encoding="utf-8")
    assert 'id="exports-page"' not in page and 'data-page="exports"' not in page
    assert "if(page==='exports') page = 'usda'" in page
    assert "buildCommodityExportSummary" not in page
    assert 'data-slice="summary"' not in desk
    assert "function demandSlice" in desk
    assert "localStorage.getItem('demand-slice:'" not in desk
    assert "localStorage.setItem('demand-slice:'" not in desk
    assert "[{id:'weeks', label:'Week over week'}, {id:'destinations', label:'Destinations'}]" in desk
    assert "function refreshExportViews" in page
    assert "function ensureExportHistory" in page
    assert "exportHistoryState = 'failed'; refreshExportViews();" in page
    assert "Exports could not be drawn" in page
    assert "function demandChoice" in desk
    assert "Demand could not be drawn" in desk
    assert "if(ids.indexOf(item)<0)" in desk
    assert "stack.style.height" not in desk
    assert ".demand-view.is-off{display:none}" in page
    assert "demand-mode" not in desk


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
        attempts.append({"executable_path": chrome, "headless": True, "args": ["--no-sandbox", "--disable-dev-shm-usage"]})
    attempts.append({"headless": True, "args": ["--no-sandbox", "--disable-dev-shm-usage"]})
    last = None
    for kwargs in attempts:
        try:
            return playwright.chromium.launch(**kwargs)
        except Exception as exc:
            last = exc
    pytest.skip(f"Chromium is not installed for the exports smoke test: {last}")


def _demand_frame(page):
    return page.evaluate(
        """() => {
          const panel = document.querySelector('#comm-exports .demand-panel');
          const stack = panel.querySelector('.demand-stack');
          const chart = panel.querySelector('.demand-view:not(.is-off) .flow-chart');
          const pos = sel => {
            const el = panel.querySelector(sel);
            return el ? Math.round(el.getBoundingClientRect().x) : null;
          };
          return {
            panel: Math.round(panel.getBoundingClientRect().height),
            hdr: Math.round(panel.querySelector('.panel-hdr').getBoundingClientRect().height),
            stackStyle: stack.style.height,
            chart: chart ? Math.round(chart.getBoundingClientRect().height) : null,
            items: pos('.demand-items'),
            slice: pos('.demand-slice'),
            mode: pos('.demand-items'),
            scroll: document.documentElement.scrollWidth <= document.documentElement.clientWidth
          };
        }"""
    )


def _export_rows(page):
    return page.evaluate(
        """() => {
          const view = document.querySelector('#comm-exports .demand-view[data-item="exports"][data-mode="table"]:not(.is-off)');
          const visible = document.querySelectorAll('#comm-exports .demand-view:not(.is-off)').length;
          if(!view) return {rows: 0, digits: false, visible};
          const text = (view.innerText || '').replace(/,/g, '');
          return {
            rows: view.querySelectorAll('tbody tr').length,
            digits: /\\d{4,}/.test(text),
            visible
          };
        }"""
    )


def test_exports_tables_render_corn_and_soybean_rows():
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    errors = []
    httpd = _server()
    try:
        with sync_playwright() as playwright:
            browser = _launch(playwright)
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.add_init_script("sessionStorage.setItem('pw-ok','1'); localStorage.clear();")
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.goto(
                    f"http://127.0.0.1:{httpd.server_address[1]}/index.html?page=usda&comm=Soybeans",
                    wait_until="networkidle",
                )
                page.wait_for_function(
                    "() => document.querySelector('#comm-toggle .tbtn.active') && document.querySelector('#comm-toggle .tbtn.active').dataset.c==='Soybeans'"
                )
                page.wait_for_function(
                    """() => {
                      const view = document.querySelector('#comm-exports .demand-view[data-item="exports"][data-mode="table"]:not(.is-off)');
                      if(!view) return false;
                      const text = (view.innerText || '').replace(/,/g, '');
                      return view.querySelectorAll('tbody tr').length >= 8 && /\\d{5,}/.test(text);
                    }""",
                    timeout=20000,
                )
                soy = _export_rows(page)
                assert soy["rows"] >= 8 and soy["digits"]
                weeks = _demand_frame(page)
                assert weeks["stackStyle"] == ""
                assert weeks["hdr"] == 40
                assert weeks["scroll"] is True

                assert page.locator("#comm-exports .demand-mode").count() == 0
                assert page.locator("#comm-exports").get_by_role("button", name="Chart", exact=True).count() == 0
                page.locator("#comm-exports .demand-items").get_by_role("button", name="Crush", exact=True).click()
                page.wait_for_function(
                    """() => {
                      const view = document.querySelector('#comm-exports .demand-view[data-item="crush"][data-mode="table"]:not(.is-off)');
                      return !!view && /\\d/.test((view.innerText || '').replace(/,/g, ''));
                    }"""
                )
                crush = _demand_frame(page)
                assert crush["panel"] < weeks["panel"]
                assert crush["items"] == weeks["items"]
                assert crush["slice"] == weeks["slice"]

                page.locator("#comm-toggle").get_by_role("button", name="Corn", exact=True).click()
                page.wait_for_function(
                    """() => {
                      const view = document.querySelector('#comm-exports .demand-view[data-item="exports"][data-mode="table"]:not(.is-off)');
                      if(!view) return false;
                      const text = (view.innerText || '').replace(/,/g, '');
                      return view.querySelectorAll('tbody tr').length >= 8 && /\\d{5,}/.test(text);
                    }""",
                    timeout=20000,
                )
                corn = _export_rows(page)
                assert corn["rows"] >= 8 and corn["digits"]
                page.locator("#comm-exports .demand-items").get_by_role("button", name="Ethanol (EIA)", exact=True).click()
                page.wait_for_selector("#comm-exports .demand-view[data-item='ethanol'][data-mode='table']:not(.is-off) tbody tr")

                page.evaluate(
                    """() => {
                      localStorage.setItem('demand-item:Wheat', 'ethanol');
                      localStorage.setItem('demand-mode:Wheat', 'poster');
                      localStorage.setItem('demand-item:Corn', 'crush');
                      localStorage.setItem('demand-mode:Soybeans', 'chart');
                    }"""
                )
                page.locator("#comm-toggle").get_by_role("button", name="Wheat", exact=True).click()
                page.wait_for_function(
                    """() => {
                      const view = document.querySelector('#comm-exports .demand-view:not(.is-off)');
                      if(!view) return false;
                      const text = (view.innerText || '').replace(/,/g, '');
                      return view.dataset.item==='exports' && view.dataset.mode==='table' && /\\d{4,}/.test(text)
                        && localStorage.getItem('demand-item:Wheat')==='exports'
                        && localStorage.getItem('demand-mode:Wheat')==='table';
                    }""",
                    timeout=20000,
                )

                page.locator("#comm-toggle").get_by_role("button", name="Canola", exact=True).click()
                page.wait_for_function(
                    """() => {
                      const panel = document.querySelector('#comm-exports .demand-panel');
                      if(!panel) return false;
                      const title = panel.querySelector('.panel-title');
                      const view = panel.querySelector('.demand-view[data-item="deliveries"]:not(.is-off)');
                      const labels = [...panel.querySelectorAll('.demand-items .tbtn')].map(b => b.textContent.trim());
                      const headers = view ? [...view.querySelectorAll('thead th')].map(th => th.textContent.replace(/\\s+/g, ' ').trim()) : [];
                      return title && title.textContent.trim()==='Demand'
                        && labels.join('|')==='Deliveries|Domestic|Canada exports|Stocks|Australia exports'
                        && view && view.querySelector('table.exp-table')
                        && headers.join('|')==='Week ending|000 t|Year ago|MY cumulative|LY cumulative|YoY'
                        && /\\d/.test((view.innerText || '').replace(/,/g, ''))
                        && ![...document.querySelectorAll('.panel-title')].some(el => el.textContent.trim()==='CGC canola')
                        && panel.querySelectorAll('.flow-chart, [data-flow]').length===0
                        && [...panel.querySelectorAll('button')].every(b => b.textContent.trim()!=='Chart' && b.textContent.trim()!=='Table');
                    }"""
                )
                canola = _demand_frame(page)
                assert canola["hdr"] == 40
                assert canola["scroll"] is True
                page.locator("#comm-exports .demand-items").get_by_role("button", name="Domestic", exact=True).click()
                page.wait_for_function(
                    """() => {
                      const view = document.querySelector('#comm-exports .demand-view[data-item="domestic"]:not(.is-off)');
                      return !!view && view.querySelectorAll('tbody tr').length >= 4 && /\\d/.test((view.innerText || '').replace(/,/g, ''));
                    }"""
                )
                page.locator("#comm-exports .demand-items").get_by_role("button", name="Canada exports", exact=True).click()
                page.wait_for_function(
                    """() => {
                      const view = document.querySelector('#comm-exports .demand-view[data-item="canada"]:not(.is-off)');
                      return !!view && view.querySelectorAll('tbody tr').length >= 4 && /\\d/.test((view.innerText || '').replace(/,/g, ''));
                    }"""
                )
                page.locator("#comm-exports .demand-items").get_by_role("button", name="Stocks", exact=True).click()
                page.wait_for_function(
                    """() => {
                      const view = document.querySelector('#comm-exports .demand-view[data-item="stocks"]:not(.is-off)');
                      if(!view) return false;
                      const row = view.querySelector('tbody tr');
                      if(!row) return false;
                      const cells = [...row.querySelectorAll('td')];
                      return cells.length===6 && cells[3].querySelector('.na') && cells[4].querySelector('.na') && /%/.test(cells[5].textContent || '');
                    }"""
                )
                page.locator("#comm-exports .demand-items").get_by_role("button", name="Australia exports", exact=True).click()
                page.wait_for_function(
                    """() => {
                      const view = document.querySelector('#comm-exports .demand-view[data-item="australia"]:not(.is-off)');
                      return !!view && view.querySelectorAll('tbody tr').length >= 1 && /\\d/.test((view.innerText || '').replace(/,/g, ''));
                    }"""
                )

                page.locator("#comm-toggle").get_by_role("button", name="Soybeans", exact=True).click()
                page.wait_for_selector("#comm-exports .demand-panel")
                page.wait_for_selector("#compare-toggle")
                assert page.locator("#balance-sheet .pace-btn").count() == 0

                page.evaluate(
                    """() => {
                      localStorage.setItem('demand-slice:Soybeans', 'summary');
                      localStorage.setItem('demand-slice:Wheat', 'not-a-view');
                      localStorage.setItem('demand-item:Soybeans', 'exports');
                      localStorage.setItem('demand-mode:Soybeans', 'table');
                    }"""
                )
                page.locator("#comm-toggle").get_by_role("button", name="Soybeans", exact=True).click()
                page.wait_for_function(
                    """() => {
                      const view = document.querySelector('#comm-exports .demand-view[data-slice="weeks"][data-mode="table"]:not(.is-off)');
                      if(!view) return false;
                      const text = view.innerText || '';
                      const headers = [...view.querySelectorAll('thead th')].map(th => th.textContent.replace(/\\s+/g, ' ').trim());
                      return view.dataset.slice==='weeks'
                        && view.querySelectorAll('table').length === 1
                        && headers[0].startsWith('Week Ending')
                        && headers.slice(1).join('|') === 'Net Sales (Wk)|Outstanding Sales|Accum. Exports (YTD)|Total Commitment|Accum. Exports YoY|Total Commitment YoY'
                        && !/metric tons|year ago|ly cumulative/i.test(text)
                        && view.querySelectorAll('tbody tr').length >= 8;
                    }""",
                    timeout=20000,
                )
                page.locator("#comm-exports .demand-slice").get_by_role("button", name="Destinations", exact=True).click()
                page.wait_for_function(
                    """() => {
                      const view = document.querySelector('#comm-exports .demand-view[data-item="exports"][data-slice="destinations"]:not(.is-off)');
                      if(!view) return false;
                      const text = (view.innerText || '').replace(/,/g, '');
                      return view.querySelectorAll('tbody tr').length >= 3 && /\\d{4,}/.test(text);
                    }""",
                    timeout=20000,
                )
                dest = _demand_frame(page)
                assert dest["panel"] > weeks["panel"]
                assert dest["slice"] == weeks["slice"]
                assert page.locator("#comm-exports .demand-slice").get_by_role("button", name="Summary").count() == 0
                page.locator("#comm-toggle").get_by_role("button", name="Wheat", exact=True).click()
                page.wait_for_function(
                    """() => {
                      const view = document.querySelector('#comm-exports .demand-view[data-slice="weeks"][data-mode="table"]:not(.is-off)');
                      return !!view && view.dataset.slice==='weeks'
                        && view.querySelectorAll('tbody tr').length >= 4;
                    }""",
                    timeout=20000,
                )
                page.locator("#comm-exports .demand-slice").get_by_role("button", name="Destinations", exact=True).click()
                page.wait_for_function(
                    """() => {
                      const view = document.querySelector('#comm-exports .demand-view[data-slice="destinations"]:not(.is-off)');
                      return !!view && view.querySelectorAll('tbody tr').length >= 1;
                    }"""
                )
                page.goto(page.url.split('?')[0] + '?page=exports', wait_until='domcontentloaded')
                page.wait_for_function("() => document.getElementById('usda-page') && getComputedStyle(document.getElementById('usda-page')).display !== 'none'")
                assert page.locator("#exports-page").count() == 0
                page.goto(page.url.split('?')[0] + '#exports', wait_until='domcontentloaded')
                page.wait_for_timeout(800)
                assert page.evaluate("() => !document.getElementById('exports-page') && (location.hash==='')")
                scroll = page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth")
                assert scroll
                assert errors == []
            finally:
                browser.close()
    finally:
        httpd.shutdown()


EXPORT_SLICE_COMMS = ("Wheat", "Corn", "Soybeans", "Meal", "Vegoils", "Cotton")


def _exports_slice(page):
    return page.evaluate(
        """() => {
          const panel = document.querySelector('#comm-exports .demand-panel');
          const buttons = panel ? [...panel.querySelectorAll('.demand-slice .tbtn')] : [];
          const active = panel ? panel.querySelector('.demand-slice .tbtn.active') : null;
          const view = document.querySelector('#comm-exports .demand-view[data-item="exports"][data-mode="table"]:not(.is-off)');
          const headers = view ? [...view.querySelectorAll('thead th')].map(th => th.textContent.replace(/\\s+/g, ' ').trim()) : [];
          return {
            labels: buttons.map(b => b.textContent.trim()),
            active: active ? active.dataset.slice : null,
            label: active ? active.textContent.trim() : '',
            slice: view ? view.dataset.slice : null,
            headers,
            rows: view ? view.querySelectorAll('tbody tr').length : 0
          };
        }"""
    )


def _wait_exports_slice(page, slice_id, timeout=20000):
    page.wait_for_function(
        """slice => {
          const view = document.querySelector('#comm-exports .demand-view[data-item="exports"][data-mode="table"]:not(.is-off)');
          const active = document.querySelector('#comm-exports .demand-slice .tbtn.active');
          return !!view && view.dataset.slice===slice && active && active.dataset.slice===slice
            && view.querySelectorAll('tbody tr').length >= 1;
        }""",
        arg=slice_id,
        timeout=timeout,
    )


def test_exports_open_on_week_over_week_by_default():
    desk = (ROOT / "js" / "desk.js").read_text(encoding="utf-8")
    assert "localStorage.getItem('demand-slice:'" not in desk
    assert "localStorage.setItem('demand-slice:'" not in desk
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
                    for (const comm of ['Wheat','Corn','Soybeans','Meal','Vegoils','Cotton']) {
                      localStorage.setItem('demand-slice:'+comm, 'destinations');
                    }
                    """
                )
                page.goto(
                    f"http://127.0.0.1:{httpd.server_address[1]}/index.html?page=usda&comm=Wheat",
                    wait_until="networkidle",
                )
                _wait_exports_slice(page, "weeks")
                wheat = _exports_slice(page)
                assert wheat["labels"] == ["Week over week", "Destinations"]
                assert wheat["active"] == "weeks"
                assert wheat["label"] == "Week over week"
                assert wheat["slice"] == "weeks"
                assert wheat["headers"][0].startswith("Week Ending")
                assert wheat["rows"] >= 4

                for comm in EXPORT_SLICE_COMMS:
                    page.locator("#comm-toggle").get_by_role("button", name=comm, exact=True).click()
                    _wait_exports_slice(page, "weeks")
                    state = _exports_slice(page)
                    assert state["labels"] == ["Week over week", "Destinations"], comm
                    assert state["active"] == "weeks", comm
                    assert state["label"] == "Week over week", comm
                    assert state["slice"] == "weeks", comm
                    assert state["headers"][0].startswith("Week Ending"), comm
                    assert state["rows"] >= 1, comm

                page.locator("#comm-toggle").get_by_role("button", name="Corn", exact=True).click()
                _wait_exports_slice(page, "weeks")
                page.locator("#comm-exports .demand-slice").get_by_role("button", name="Destinations", exact=True).click()
                _wait_exports_slice(page, "destinations")
                corn_dest = _exports_slice(page)
                assert corn_dest["active"] == "destinations"
                assert corn_dest["headers"][0] != "Week Ending"

                page.locator("#comm-toggle").get_by_role("button", name="Soybeans", exact=True).click()
                _wait_exports_slice(page, "weeks")
                soy = _exports_slice(page)
                assert soy["active"] == "weeks"
                assert soy["label"] == "Week over week"

                page.locator("#comm-toggle").get_by_role("button", name="Corn", exact=True).click()
                _wait_exports_slice(page, "weeks")
                corn_back = _exports_slice(page)
                assert corn_back["active"] == "weeks"
                assert corn_back["label"] == "Week over week"

                page.reload(wait_until="networkidle")
                page.locator("#comm-toggle").get_by_role("button", name="Corn", exact=True).click()
                _wait_exports_slice(page, "weeks")
                corn_reload = _exports_slice(page)
                assert corn_reload["labels"] == ["Week over week", "Destinations"]
                assert corn_reload["active"] == "weeks"
                assert corn_reload["slice"] == "weeks"
            finally:
                browser.close()
    finally:
        httpd.shutdown()
