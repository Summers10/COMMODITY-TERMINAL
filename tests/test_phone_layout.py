"""Phone layout stays readable, and desktop layout stays unchanged."""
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


PHONE_AUDIT = """() => {
  const issues = [];
  const pageScroll = document.documentElement.scrollWidth;
  if (pageScroll > window.innerWidth + 1) issues.push('page overflow ' + pageScroll);

  const tabs = [...document.querySelectorAll('.page-tab')].map(el => getComputedStyle(el).textTransform);
  if (tabs.some(value => value !== 'uppercase')) issues.push('nav not uppercase');

  const chips = document.querySelector('#comm-toggle, #spreads-toggle, #cftc-root .toggle');
  if (chips) {
    const style = getComputedStyle(chips);
    if (style.flexWrap !== 'nowrap') issues.push('chip bar wraps');
    const buttons = [...chips.querySelectorAll('.tbtn')];
    if (buttons.length > 1) {
      const top = buttons[0].getBoundingClientRect().top;
      if (buttons.some(btn => Math.abs(btn.getBoundingClientRect().top - top) > 2)) issues.push('chip bar multi-row');
    }
  }

  document.querySelectorAll('table').forEach(table => {
    if (!table.getClientRects().length) return;
    const host = table.closest('.phone-scroll') || table.parentElement;
    const cells = [...table.querySelectorAll('th, td')];
    cells.forEach(cell => {
      if ((cell.colSpan || 1) > 1) return;
      if (!cell.getClientRects().length || cell.clientWidth < 2) return;
      const text = cell.textContent.trim();
      if (!text) return;
      const style = getComputedStyle(cell);
      if (style.whiteSpace === 'nowrap' && cell.scrollWidth > cell.clientWidth + 2) {
        issues.push('clipped ' + text.slice(0, 24));
      }
      if (cell.cellIndex === 0 && /[A-Za-z]{5,}/.test(text)) {
        const words = text.split(/\\s+/);
        words.forEach(word => {
          if (word.length < 8) return;
          const range = document.createRange();
          const node = [...cell.childNodes].find(n => n.nodeType === 3 && n.textContent.includes(word));
          if (!node) return;
          const start = node.textContent.indexOf(word);
          range.setStart(node, start);
          range.setEnd(node, start + word.length);
          const rects = [...range.getClientRects()];
          if (rects.length > 1) issues.push('midword ' + word);
        });
      }
    });
    if (table.classList.contains('phone-wide')) {
      const first = table.querySelector('tbody td:first-child, thead th:first-child');
      if (first && getComputedStyle(first).position !== 'sticky') issues.push('first column not sticky');
      if (host && host.scrollWidth > host.clientWidth + 2 && !host.classList.contains('phone-scroll')) {
        issues.push('wide table missing scroll host');
      }
    }
  });
  return issues;
}"""


def test_phone_css_and_js_abandon_the_nine_column_squeeze():
    css = (ROOT / "phone.css").read_text(encoding="utf-8")
    js = (ROOT / "phone.js").read_text(encoding="utf-8")
    assert "phone-bal-7" not in css
    assert "font-size: 7px" not in css
    assert "grid-template-columns: repeat(4" not in css
    assert "compactNumbers" not in js
    assert "shortenHeaders" not in js
    assert "fitBalance" not in js
    assert "autoScrollBalance" in js
    assert "text-transform: uppercase" in css


def test_phone_tables_are_readable_and_balance_sheets_open_on_the_latest_year():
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

                chips = page.evaluate(
                    """() => {
                      const bar = document.getElementById('comm-toggle');
                      const buttons = [...bar.querySelectorAll('.tbtn')];
                      const top = buttons[0].getBoundingClientRect().top;
                      return {
                        wrap: getComputedStyle(bar).flexWrap,
                        rows: buttons.some(btn => Math.abs(btn.getBoundingClientRect().top - top) > 2),
                        scroll: bar.scrollWidth > bar.clientWidth + 2
                      };
                    }"""
                )
                assert chips["wrap"] == "nowrap"
                assert chips["rows"] is False
                assert chips["scroll"] is True

                chip_fit = page.evaluate(
                    """() => {
                      const center = btn => {
                        const box = btn.getBoundingClientRect();
                        const range = document.createRange();
                        range.selectNodeContents(btn);
                        const text = range.getBoundingClientRect();
                        const mid = (text.top + text.bottom) / 2;
                        const chipMid = (box.top + box.bottom) / 2;
                        return {
                          height: Math.round(box.height),
                          centered: Math.abs(mid - chipMid) <= 1.5,
                          display: getComputedStyle(btn).display
                        };
                      };
                      const comm = center(document.querySelector('#comm-toggle .tbtn'));
                      const country = center(document.querySelector('#balance-toggle .tbtn'));
                      return {comm, country};
                    }"""
                )
                assert chip_fit["comm"]["centered"] is True
                assert chip_fit["comm"]["display"] == "flex" or chip_fit["comm"]["display"] == "inline-flex"
                assert chip_fit["comm"]["height"] == chip_fit["country"]["height"]

                nav = page.locator(".page-tab").evaluate_all(
                    "els => els.map(el => getComputedStyle(el).textTransform)"
                )
                assert nav == ["uppercase", "uppercase", "uppercase", "uppercase"]

                sheet = page.evaluate(
                    """() => {
                      const table = document.querySelector('#balance-sheet table.bal-table');
                      const host = table.closest('.phone-scroll');
                      const headers = [...table.querySelectorAll('thead th')].map(th => th.textContent.trim());
                      const latest = [...table.querySelectorAll('thead th')].find(th => th.classList.contains('latest'));
                      const prior = [...table.querySelectorAll('thead th')].find(th => /Prior|10-yr avg/.test(th.textContent));
                      const chg = [...table.querySelectorAll('thead th')].at(-1);
                      const hostBox = host.getBoundingClientRect();
                      const visible = el => {
                        const box = el.getBoundingClientRect();
                        return box.left >= hostBox.left - 1 && box.right <= hostBox.right + 1;
                      };
                      const first = table.querySelector('tbody td:first-child');
                      return {
                        cols: headers.length,
                        headers,
                        sticky: getComputedStyle(first).position,
                        hostScroll: host.scrollLeft,
                        hostMax: host.scrollWidth - host.clientWidth,
                        latestVisible: latest ? visible(latest) : false,
                        priorVisible: prior ? visible(prior) : false,
                        chgVisible: chg ? visible(chg) : false,
                        font: parseFloat(getComputedStyle(table.querySelector('tbody td:nth-child(2)')).fontSize)
                      };
                    }"""
                )
                assert sheet["cols"] == 9
                assert sheet["sticky"] == "sticky"
                assert sheet["hostScroll"] > 0
                assert sheet["latestVisible"] is True
                assert sheet["priorVisible"] is True
                assert sheet["chgVisible"] is True
                assert sheet["font"] >= 12

                page.locator("#balance-toggle").get_by_role("button", name="Canada", exact=True).click()
                page.wait_for_timeout(500)
                switched = page.evaluate(
                    """() => {
                      const table = document.querySelector('#balance-sheet table.bal-table');
                      const host = table.closest('.phone-scroll');
                      const latest = [...table.querySelectorAll('thead th')].find(th => th.classList.contains('latest'));
                      const hostBox = host.getBoundingClientRect();
                      const box = latest.getBoundingClientRect();
                      return host.scrollLeft > 0 && box.right <= hostBox.right + 1;
                    }"""
                )
                assert switched is True

                sections = page.evaluate(
                    """() => {
                      const table = document.querySelector('#balance-sheet table.bal-table');
                      const host = table.closest('.phone-scroll');
                      const hostBox = host.getBoundingClientRect();
                      return [...table.querySelectorAll('tr.row-section')].map(tr => {
                        const label = tr.querySelector('.phone-sec-label') || tr.cells[0];
                        const box = label.getBoundingClientRect();
                        return {
                          text: label.textContent.trim(),
                          visible: box.width > 8 && box.left >= hostBox.left - 1 && box.right <= hostBox.right + 1 && box.left < hostBox.left + 28
                        };
                      });
                    }"""
                )
                assert sections
                assert all(item["visible"] for item in sections), sections
                assert any(item["text"].upper() == "SUPPLY" for item in sections)

                issues = page.evaluate(PHONE_AUDIT)
                assert issues == [], issues

                page.locator('#cal-cot-toggle [data-view="spreads"]').click()
                page.wait_for_selector('.cal-cot-view[data-view="spreads"] table.spreads-table')
                page.wait_for_timeout(500)
                headers = page.locator('.cal-cot-view[data-view="spreads"] table.spreads-table thead th').evaluate_all(
                    """els => els.map(el => {
                      const clone = el.cloneNode(true);
                      clone.querySelectorAll('.prov-card, .prov-i').forEach(node => node.remove());
                      return clone.textContent.trim();
                    })"""
                )
                assert headers == ["Spread", "Value", "Day", "Week", "Full carry", "% carry", "Per month"]
                issues = page.evaluate(PHONE_AUDIT)
                assert issues == [], issues

                page.locator("button.page-tab[data-page=spreads]").click()
                page.wait_for_timeout(600)
                market = page.evaluate(
                    """() => {
                      const btn = document.querySelector('#spreads-toggle .tbtn');
                      const box = btn.getBoundingClientRect();
                      const range = document.createRange();
                      range.selectNodeContents(btn);
                      const text = range.getBoundingClientRect();
                      const mid = (text.top + text.bottom) / 2;
                      const chipMid = (box.top + box.bottom) / 2;
                      return {height: Math.round(box.height), centered: Math.abs(mid - chipMid) <= 1.5};
                    }"""
                )
                assert market["centered"] is True
                assert market["height"] == chip_fit["country"]["height"]

                page.locator("button.page-tab[data-page=cftc]").click()
                page.wait_for_timeout(700)
                page.locator("#cftc-root .phone-scroll").first.evaluate("el => { el.scrollLeft = el.scrollWidth; }")
                cftc_sections = page.evaluate(
                    """() => {
                      const table = document.querySelector('#cftc-root table.phone-wide');
                      const host = table.closest('.phone-scroll');
                      const hostBox = host.getBoundingClientRect();
                      return [...table.querySelectorAll('tr.cftc-row-section')].map(tr => {
                        const label = tr.querySelector('.phone-sec-label') || tr.cells[0];
                        const box = label.getBoundingClientRect();
                        return {
                          text: label.textContent.trim(),
                          scroll: host.scrollLeft,
                          visible: box.width > 8 && box.left >= hostBox.left - 1 && box.left < hostBox.left + 28 && box.right <= hostBox.right + 1
                        };
                      });
                    }"""
                )
                assert cftc_sections
                assert all(item["scroll"] > 0 for item in cftc_sections)
                assert all(item["visible"] for item in cftc_sections), cftc_sections
                assert any(item["text"].upper().startswith("GRAINS") for item in cftc_sections)

                for tab in ("cftc", "spreads", "summary"):
                    page.locator(f"button.page-tab[data-page={tab}]").click()
                    page.wait_for_timeout(600)
                    issues = page.evaluate(PHONE_AUDIT)
                    assert issues == [], (tab, issues)
                    assert page.evaluate("() => document.documentElement.scrollWidth") <= 391
            finally:
                browser.close()
    finally:
        httpd.shutdown()


def test_desktop_spreads_layout_stays_side_by_side():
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
                        nav: getComputedStyle(document.querySelector('.page-tab[data-page=cftc]')).textTransform,
                        scroll: document.documentElement.scrollWidth
                      };
                    }"""
                )
                assert layout["display"] != "block" or layout["curveLeft"] >= layout["tableRight"] - 2
                assert layout["curveLeft"] >= layout["tableRight"] - 2
                assert layout["curveW"] == 580
                assert layout["curveH"] == 345
                assert layout["phoneWide"] is False
                assert layout["nav"] != "uppercase" or page.locator('.page-tab[data-page=cftc]').inner_text() == "Positioning"
                assert layout["scroll"] <= 1280
            finally:
                browser.close()
    finally:
        httpd.shutdown()
