"""Fundamentals Spreads toggle shows the nearest calendar spreads and the forward curve."""
from __future__ import annotations

import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPREAD_LIMIT = 8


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


def _open_spreads(page, label):
    page.locator("#comm-toggle").get_by_role("button", name=label, exact=True).click()
    page.wait_for_selector(".cal-cot")
    page.wait_for_function("() => typeof SPREADS !== 'undefined' && SPREADS && SPREADS.markets")
    page.wait_for_function("""() => {
      const btn = document.querySelector('#cal-cot-toggle [data-view="spreads"]');
      return btn && !btn.disabled;
    }""")
    page.locator('#cal-cot-toggle [data-view="spreads"]').click()
    page.wait_for_selector('.cal-cot-view[data-view="spreads"] table.spreads-table')
    page.wait_for_selector('.cal-cot-view[data-view="spreads"] .spreads-curve svg')


def _panel(page):
    return page.evaluate(
        """() => {
          const view = document.querySelector('.cal-cot-view[data-view="spreads"]');
          const table = view && view.querySelector('table.spreads-table');
          const rows = table ? [...table.querySelectorAll('tbody tr.spreads-row')] : [];
          const panel = document.querySelector('.cal-cot');
          const split = view && view.querySelector('.fund-spreads-split');
          const curve = view && view.querySelector('.fund-spreads-curve');
          const tableBox = table ? table.getBoundingClientRect() : null;
          const curveBox = curve ? curve.getBoundingClientRect() : null;
          const splitBox = split ? split.getBoundingClientRect() : null;
          return {
            active: document.querySelector('#cal-cot-toggle .tbtn.active')?.dataset.view,
            defaultCalendar: document.querySelector('#cal-cot-toggle [data-view="calendar"]')?.classList.contains('active'),
            rows: rows.map(tr => tr.dataset.spread),
            dividers: table ? table.querySelectorAll('tr.spreads-crop-div').length : 0,
            cols: table ? table.querySelectorAll('thead th').length : 0,
            headers: table ? [...table.querySelectorAll('thead th')].map(th => (th.childNodes[0] && th.childNodes[0].textContent || th.textContent).trim()) : [],
            full: rows[0] && rows[0].cells[4] ? rows[0].cells[4].textContent.trim() : '',
            pct: rows[0] && rows[0].cells[5] ? rows[0].cells[5].textContent.trim() : '',
            curve: !!(view && view.querySelector('.spreads-curve svg')),
            curveTitle: !!(view && /forward curve/i.test(view.textContent || '')),
            tableW: tableBox ? Math.round(tableBox.width) : 0,
            tableH: tableBox ? Math.round(tableBox.height) : 0,
            curveH: curveBox ? Math.round(curveBox.height) : 0,
            tableTop: tableBox ? Math.round(tableBox.top) : 0,
            curveTop: curveBox ? Math.round(curveBox.top) : 0,
            tableLeft: tableBox ? Math.round(tableBox.left) : 0,
            curveLeft: curveBox ? Math.round(curveBox.left) : 0,
            splitW: splitBox ? Math.round(splitBox.width) : 0,
            panelW: panel ? Math.round(panel.getBoundingClientRect().width) : 0,
            disabled: document.querySelector('#cal-cot-toggle [data-view="spreads"]')?.disabled,
            scroll: document.documentElement.scrollWidth
          };
        }"""
    )


def test_fundamentals_spreads_toggle_mapping_limit_and_disabled():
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
                page.wait_for_function("() => typeof SPREADS !== 'undefined' && SPREADS && SPREADS.markets")

                assert page.locator('#cal-cot-toggle [data-view="calendar"]').get_attribute("class").find("active") >= 0
                _open_spreads(page, "Canola")
                canola = _panel(page)
                assert canola["active"] == "spreads"
                canola_expected = page.evaluate(f"() => SPREADS.markets.canola.spreads.filter(r => r.kind==='calendar').slice(0,{SPREAD_LIMIT}).map(r => r.id)")
                assert canola["rows"] == canola_expected
                assert len(canola["rows"]) == SPREAD_LIMIT
                canola_dividers = page.evaluate(f"() => SPREADS.markets.canola.spreads.filter(r => r.kind==='calendar').slice(0,{SPREAD_LIMIT}).filter(r => r.old_to_new).length")
                assert canola["dividers"] == canola_dividers
                assert canola["cols"] == 7
                assert canola["headers"][:5] == ["Spread", "Value", "Day", "Week", "Full carry"]
                expected = page.evaluate("""() => {
                  const row = SPREADS.markets.canola.spreads.find(item => item.kind === 'calendar') || SPREADS.markets.canola.spreads[0];
                  const pct = row.carry_pct != null ? Number(row.carry_pct) : -Number(row.pct_carry);
                  return {full: (-Math.abs(Number(row.full_carry))).toFixed(2), pct: pct.toFixed(1) + '%'};
                }""")
                assert canola["full"] == expected["full"]
                assert canola["pct"] == expected["pct"]
                assert canola["curve"] is True
                assert canola["curveTitle"] is True
                assert canola["tableLeft"] < canola["curveLeft"]
                assert abs(canola["tableH"] - canola["curveH"]) <= 2
                assert abs(canola["tableTop"] - canola["curveTop"]) <= 2
                assert canola["tableW"] < canola["panelW"] - 40
                assert canola["splitW"] <= canola["panelW"]
                assert canola["scroll"] <= 1280

                page.locator("#comm-toggle").get_by_role("button", name="Wheat", exact=True).click()
                page.wait_for_selector(".cal-cot")
                assert page.evaluate("() => document.querySelector('#cal-cot-toggle .tbtn.active').dataset.view") == "calendar"
                _open_spreads(page, "Wheat")
                wheat = _panel(page)
                wheat_expected = page.evaluate(f"() => SPREADS.markets.chicago_wheat.spreads.filter(r => r.kind==='calendar').slice(0,{SPREAD_LIMIT}).map(r => r.id)")
                assert wheat["rows"] == wheat_expected
                wheat_dividers = page.evaluate(f"() => SPREADS.markets.chicago_wheat.spreads.filter(r => r.kind==='calendar').slice(0,{SPREAD_LIMIT}).filter(r => r.old_to_new).length")
                assert wheat["dividers"] == wheat_dividers
                assert wheat["curve"] is True
                assert abs(wheat["tableH"] - wheat["curveH"]) <= 2
                chicago_first = page.evaluate("() => SPREADS.markets.chicago_wheat.spreads.find(r => r.kind==='calendar').id")
                assert wheat["rows"][0] == chicago_first

                page.locator("#balance-toggle").get_by_role("button", name="US", exact=True).click()
                page.wait_for_selector("#us-wheat-scope")
                page.locator("#us-wheat-scope").get_by_role("button", name="By class", exact=True).click()
                page.wait_for_selector("#wheat-class-toggle")
                page.locator('#wheat-class-toggle [data-wclass="Hard Red Winter"]').click()
                page.wait_for_timeout(200)
                hrw = _panel(page)
                kc_first = page.evaluate("() => SPREADS.markets.kc_wheat.spreads.find(r => r.kind==='calendar').value")
                shown = page.locator('.cal-cot-view[data-view="spreads"] tr.spreads-row').first.locator("td").nth(1).inner_text()
                assert hrw["active"] == "spreads"
                assert shown == page.evaluate("(v) => spreadsNum(v)", kc_first)

                page.locator('#wheat-class-toggle [data-wclass="Soft Red Winter"]').click()
                page.wait_for_timeout(200)
                srw = page.locator('.cal-cot-view[data-view="spreads"] tr.spreads-row').first.locator("td").nth(1).inner_text()
                chicago_value = page.evaluate("() => spreadsNum(SPREADS.markets.chicago_wheat.spreads.find(r => r.kind==='calendar').value)")
                assert srw == chicago_value

                page.locator('#wheat-class-toggle [data-wclass="Hard Red Spring"]').click()
                page.wait_for_timeout(200)
                hrs = page.locator('.cal-cot-view[data-view="spreads"] tr.spreads-row').first.locator("td").nth(1).inner_text()
                mpls_value = page.evaluate("() => spreadsNum(SPREADS.markets.minneapolis_wheat.spreads.find(r => r.kind==='calendar').value)")
                assert hrs == mpls_value

                mapping = {
                    "Corn": "corn",
                    "Soybeans": "soybeans",
                    "Oats": "oats",
                    "Meal": "soybean_meal",
                    "Vegoils": "soybean_oil",
                }
                for label, market_id in mapping.items():
                    _open_spreads(page, label)
                    shown_rows = _panel(page)["rows"]
                    expected = page.evaluate(
                        f"(id) => SPREADS.markets[id].spreads.filter(r => r.kind==='calendar').slice(0,{SPREAD_LIMIT}).map(r => r.id)",
                        market_id,
                    )
                    assert shown_rows == expected, label
                    panel = _panel(page)
                    assert panel["curve"] is True, label
                    assert abs(panel["tableH"] - panel["curveH"]) <= 2, label

                page.locator("#comm-toggle").get_by_role("button", name="Oats", exact=True).click()
                page.wait_for_selector(".cal-cot")
                page.wait_for_function("""() => {
                  const btn = document.querySelector('#cal-cot-toggle [data-view="spreads"]');
                  return btn && !btn.disabled;
                }""")
                oats = _panel(page)
                assert oats["disabled"] is False
                page.locator("#comm-toggle").get_by_role("button", name="Wheat", exact=True).click()
                page.wait_for_selector(".cal-cot")
                assert page.evaluate("() => document.querySelector('#cal-cot-toggle .tbtn.active').dataset.view") == "calendar"

                softs = {"Cotton": "cotton", "Coffee": "coffee", "Sugar": "sugar"}
                for label, market_id in softs.items():
                    _open_spreads(page, label)
                    panel = _panel(page)
                    expected = page.evaluate(
                        f"(id) => SPREADS.markets[id].spreads.filter(r => r.kind==='calendar').slice(0,{SPREAD_LIMIT}).map(r => r.id)",
                        market_id,
                    )
                    assert panel["rows"] == expected, label
                    assert panel["headers"] == ["Spread", "Value", "Day", "Week", "Per month"]
                    assert panel["cols"] == 5
                    assert panel["curve"] is True
                    assert abs(panel["tableH"] - panel["curveH"]) <= 2, label
                    assert "Full carry" not in page.locator(".cal-cot").inner_text()

                page.locator("#comm-toggle").get_by_role("button", name="Energy", exact=True).click()
                page.wait_for_selector(".cal-cot")
                page.wait_for_function("""() => {
                  const btn = document.querySelector('#cal-cot-toggle [data-view="spreads"]');
                  return btn && !btn.disabled;
                }""")
                page.locator('#cal-cot-toggle [data-view="spreads"]').click()
                page.wait_for_selector('.cal-cot-view[data-view="spreads"] table.spreads-table')
                page.wait_for_selector('.cal-cot-view[data-view="spreads"] .spreads-curve svg')
                energy_chips = page.locator("#fund-spreads-market .tbtn").evaluate_all("els => els.map(el => el.textContent.trim())")
                assert energy_chips == ["WTI", "Nat Gas", "RBOB", "ULSD"]
                wti_rows = _panel(page)["rows"]
                expected_wti = page.evaluate(f"() => SPREADS.markets.wti.spreads.filter(r => r.kind==='calendar').slice(0,{SPREAD_LIMIT}).map(r => r.id)")
                assert wti_rows == expected_wti
                page.locator('#fund-spreads-market .tbtn[data-m="natural_gas"]').click()
                page.wait_for_selector('.cal-cot-view[data-view="spreads"] .spreads-curve svg')
                page.wait_for_timeout(200)
                ng_rows = _panel(page)["rows"]
                expected_ng = page.evaluate(f"() => SPREADS.markets.natural_gas.spreads.filter(r => r.kind==='calendar').slice(0,{SPREAD_LIMIT}).map(r => r.id)")
                assert ng_rows == expected_ng
                assert _panel(page)["cols"] == 5
                assert _panel(page)["curve"] is True

                page.locator("#comm-toggle").get_by_role("button", name="Livestock", exact=True).click()
                page.wait_for_selector(".cal-cot")
                page.wait_for_function("""() => {
                  const btn = document.querySelector('#cal-cot-toggle [data-view="spreads"]');
                  return btn && !btn.disabled;
                }""")
                page.locator('#cal-cot-toggle [data-view="spreads"]').click()
                page.wait_for_selector('.cal-cot-view[data-view="spreads"] table.spreads-table')
                page.wait_for_selector('.cal-cot-view[data-view="spreads"] .spreads-curve svg')
                live_chips = page.locator("#fund-spreads-market .tbtn").evaluate_all("els => els.map(el => el.textContent.trim())")
                assert live_chips == ["Live Cattle", "Lean Hogs", "Feeder Cattle"]
                live_rows = _panel(page)["rows"]
                expected_live = page.evaluate(f"() => SPREADS.markets.live_cattle.spreads.filter(r => r.kind==='calendar').slice(0,{SPREAD_LIMIT}).map(r => r.id)")
                assert live_rows == expected_live
                page.locator('#fund-spreads-market .tbtn[data-m="lean_hogs"]').click()
                page.wait_for_selector('.cal-cot-view[data-view="spreads"] .spreads-curve svg')
                page.wait_for_timeout(200)
                hog_rows = _panel(page)["rows"]
                expected_hogs = page.evaluate(f"() => SPREADS.markets.lean_hogs.spreads.filter(r => r.kind==='calendar').slice(0,{SPREAD_LIMIT}).map(r => r.id)")
                assert hog_rows == expected_hogs
            finally:
                browser.close()
    finally:
        httpd.shutdown()
