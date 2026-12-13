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
    assert 'id="exports-page"' in page and 'id="exports-root"' in page
    assert "function refreshExportViews" in page
    assert "function ensureExportHistory" in page
    assert "exportHistoryState = 'failed'; refreshExportViews();" in page
    assert "Exports could not be drawn" in page
    assert "function demandChoice" in desk
    assert "Demand could not be drawn" in desk
    assert "if(ids.indexOf(item)<0)" in desk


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

                page.locator("#comm-exports .demand-mode").get_by_role("button", name="Chart", exact=True).click()
                page.wait_for_selector("#comm-exports .demand-view[data-item='exports'][data-mode='chart']:not(.is-off) svg polyline")
                page.locator("#comm-exports .demand-mode").get_by_role("button", name="Table", exact=True).click()
                page.locator("#comm-exports .demand-items").get_by_role("button", name="Crush", exact=True).click()
                page.wait_for_function(
                    """() => {
                      const view = document.querySelector('#comm-exports .demand-view[data-item="crush"][data-mode="table"]:not(.is-off)');
                      return !!view && /\\d/.test((view.innerText || '').replace(/,/g, ''));
                    }"""
                )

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
                page.locator("#comm-exports .demand-items").get_by_role("button", name="Ethanol", exact=True).click()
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
                      const title = [...document.querySelectorAll('.panel-title')].find(el => el.textContent.trim()==='CGC canola');
                      if(!title) return false;
                      const panel = title.closest('.panel');
                      return panel && /\\d/.test((panel.innerText || '').replace(/,/g, ''));
                    }"""
                )

                page.locator("#comm-toggle").get_by_role("button", name="Soybeans", exact=True).click()
                page.wait_for_selector("#comm-exports .demand-panel")
                page.locator(".pace-btn").click()
                page.wait_for_function(
                    """() => [...document.querySelectorAll('td.pace-stat')].some(td => /YTD/.test(td.getAttribute('data-pace') || ''))""",
                    timeout=20000,
                )

                page.locator(".page-tab[data-page='exports']").click()
                page.wait_for_function(
                    """() => {
                      function row(name){
                        const tr = [...document.querySelectorAll('#exports-root tr.exp-click')].find(el => el.dataset.c===name);
                        if(!tr) return false;
                        return /\\d{4,}/.test((tr.innerText || '').replace(/,/g, ''));
                      }
                      return row('CORN - UNMILLED') && row('SOYBEANS');
                    }""",
                    timeout=20000,
                )
                page.locator("#exports-root tr.exp-click[data-c='SOYBEANS']").click()
                page.wait_for_function(
                    """() => {
                      const box = document.querySelector('#exports-detail');
                      if(!box) return false;
                      const text = (box.innerText || '').replace(/,/g, '');
                      return /week over week/i.test(text) && box.querySelectorAll('tbody tr').length >= 8 && /\\d{5,}/.test(text);
                    }"""
                )
                page.locator("#exports-detail").get_by_role("button", name="Country Breakdown", exact=True).click()
                page.wait_for_function(
                    """() => {
                      const box = document.querySelector('#exports-detail');
                      return !!box && /by country/i.test(box.innerText || '') && box.querySelectorAll('tbody tr').length >= 1;
                    }"""
                )
                scroll = page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth")
                assert scroll
                assert errors == []
            finally:
                browser.close()
    finally:
        httpd.shutdown()
