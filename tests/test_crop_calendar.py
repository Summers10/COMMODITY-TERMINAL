"""Crop calendar keeps P and H, outlines the key window, and puts weather notes in tooltips."""
from __future__ import annotations

import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "index.html").read_text(encoding="utf-8")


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
    pytest.skip(f"Chromium is not installed for crop calendar tests: {last}")


def test_crop_calendar_source_keeps_markers_and_hides_legend():
    assert "fillMark:'F'" not in PAGE
    assert "fillMark:'S'" not in PAGE
    assert "cal-fill" not in PAGE
    assert "function cropCalendarKeyClasses" in PAGE
    assert "cal-key-start" in PAGE
    assert "cal-key-end" in PAGE
    assert "CROP_CALENDAR_WATCH" in PAGE
    assert "function cropCalendarTip" in PAGE
    assert "data-cal-tip" in PAGE
    assert "Mato Grosso and Parana" in PAGE
    assert "Late soybean planting or harvest delays safrinha corn." in PAGE
    assert "Heat above about 30°C during flowering cuts pod set." in PAGE
    assert "F is fill" not in PAGE
    assert "S is sucrose" not in PAGE
    visible = PAGE.split("<body", 1)[1]
    assert "Mato Grosso and Parana" not in visible.split("<script", 1)[0]


def _calendar_state(page, origin, month_index):
    return page.evaluate(
        """([origin, monthIndex]) => {
          const table = document.querySelector('.cal-cot table.cal-table');
          const row = [...table.querySelectorAll('tbody tr')].find(tr => tr.cells[0] && tr.cells[0].textContent.trim() === origin);
          const cell = row.cells[monthIndex];
          const after = getComputedStyle(cell, '::after');
          return {
            text: cell.textContent.trim(),
            tip: cell.getAttribute('data-cal-tip') || '',
            key: cell.classList.contains('cal-key'),
            start: cell.classList.contains('cal-key-start'),
            end: cell.classList.contains('cal-key-end'),
            bg: getComputedStyle(cell).backgroundColor,
            width: cell.getBoundingClientRect().width,
            afterLeft: after.borderLeftWidth,
            afterRight: after.borderRightWidth,
            afterTop: after.borderTopWidth,
            afterBottom: after.borderBottomWidth,
            afterColor: after.borderTopColor
          };
        }""",
        [origin, month_index],
    )


def _origin_month_labels(page):
    return page.evaluate(
        """() => {
          const table = document.querySelector('.cal-cot table.cal-table');
          return [...table.querySelectorAll('tbody tr')].flatMap(tr => {
            if (!tr.cells[0] || tr.classList.contains('cftc-row-section')) return [];
            return [...tr.cells].slice(1).map(td => td.textContent.trim());
          });
        }"""
    )


def test_crop_calendar_markers_and_tooltips():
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
                page.wait_for_selector(".cal-cot table.cal-table")

                coverage = page.evaluate(
                    """() => CROP_CALENDAR.map(row => {
                      const marked = new Set([...(row.plant||[]), ...(row.harvest||[]), ...(row.fill||[])]);
                      const missing = [...marked].filter(m => !(row.notes && (row.notes[m] || row.notes[String(m)])));
                      const watch = CROP_CALENDAR_WATCH[row.section+'|'+row.origin] || {};
                      const tips = [...marked].map(m => cropCalendarTip(row, m));
                      const key = [];
                      for (let m = 1; m <= 12; m++) key.push(cropCalendarKeyClasses(row, m).join(' '));
                      return {
                        keyName: row.section+'|'+row.origin,
                        fill: row.fill || [],
                        missing,
                        regions: watch.regions || '',
                        maxLines: Math.max(...tips.map(t => t.split('\\n').length), 0),
                        hasFill: !!(row.fill && row.fill.length),
                        key
                      };
                    })"""
                )
                assert len(coverage) == 41
                for row in coverage:
                    assert row["hasFill"], row["keyName"]
                    assert row["missing"] == [], row
                    assert row["regions"], row["keyName"]
                    assert row["maxLines"] <= 4, row
                    fill = set(row["fill"])
                    for month in range(1, 13):
                        classes = set(row["key"][month - 1].split()) - {""}
                        if month not in fill:
                            assert classes == set(), (row["keyName"], month, classes)
                            continue
                        assert "cal-key" in classes
                        start = month == 1 or (month - 1) not in fill
                        end = month == 12 or (month + 1) not in fill
                        assert ("cal-key-start" in classes) is start, (row["keyName"], month, classes)
                        assert ("cal-key-end" in classes) is end, (row["keyName"], month, classes)

                page.locator("#comm-toggle").get_by_role("button", name="Soybeans", exact=True).click()
                page.wait_for_selector(".cal-cot table.cal-table")
                labels = _origin_month_labels(page)
                assert "F" not in labels
                assert "S" not in labels

                us_fill = _calendar_state(page, "United States", 8)
                assert us_fill["text"] == ""
                assert us_fill["key"] is True
                assert us_fill["start"] is True
                assert us_fill["end"] is True
                assert us_fill["bg"] in ("rgba(0, 0, 0, 0)", "transparent")
                assert us_fill["afterLeft"] != "0px"
                assert us_fill["afterRight"] != "0px"
                assert "Pod fill" in us_fill["tip"]
                assert "moisture" in us_fill["tip"].lower()
                assert "Illinois and Iowa" in us_fill["tip"]
                us_plant = _calendar_state(page, "United States", 5)
                assert us_plant["text"] == "P"
                assert us_plant["key"] is False
                us_harvest = _calendar_state(page, "United States", 10)
                assert us_harvest["text"] == "H"
                us_offseason = _calendar_state(page, "United States", 1)
                assert us_offseason["text"] == ""
                assert us_offseason["tip"] == ""
                us_bloom = _calendar_state(page, "United States", 7)
                assert us_bloom["text"] == ""
                assert "Bloom" in us_bloom["tip"]

                brazil_plant = _calendar_state(page, "Brazil", 10)
                assert brazil_plant["text"] == "P"
                assert "Mato Grosso and Parana" in brazil_plant["tip"]
                assert "safrinha corn" in brazil_plant["tip"]
                brazil_dec = _calendar_state(page, "Brazil", 12)
                assert brazil_dec["text"] == "P"
                assert brazil_dec["key"] is True
                assert brazil_dec["start"] is True
                assert brazil_dec["end"] is True
                assert brazil_dec["bg"] not in ("rgba(0, 0, 0, 0)", "transparent")
                brazil_jan = _calendar_state(page, "Brazil", 1)
                assert brazil_jan["text"] == "H"
                assert brazil_jan["key"] is True
                assert brazil_jan["start"] is True
                assert brazil_jan["end"] is False
                brazil_feb = _calendar_state(page, "Brazil", 2)
                assert brazil_feb["text"] == "H"
                assert brazil_feb["key"] is True
                assert brazil_feb["start"] is False
                assert brazil_feb["end"] is True
                assert brazil_jan["afterRight"] == "0px"
                assert brazil_feb["afterLeft"] == "0px"
                plant_width = brazil_plant["width"]
                assert abs(brazil_dec["width"] - plant_width) <= 1

                page.locator("#comm-toggle").get_by_role("button", name="Canola", exact=True).click()
                page.wait_for_selector(".cal-cot table.cal-table")
                canola = _calendar_state(page, "Canada", 7)
                assert canola["text"] == ""
                assert canola["key"] is True
                assert canola["start"] is True
                assert "30°C" in canola["tip"]
                assert "Saskatchewan and Alberta" in canola["tip"]
                canola_overlap = _calendar_state(page, "Canada", 8)
                assert canola_overlap["text"] == "H"
                assert canola_overlap["key"] is True
                assert canola_overlap["end"] is True

                page.locator("#comm-toggle").get_by_role("button", name="Sugar", exact=True).click()
                page.wait_for_selector(".cal-cot table.cal-table")
                sugar_labels = _origin_month_labels(page)
                assert "S" not in sugar_labels
                sugar = _calendar_state(page, "Brazil (Center-South)", 1)
                assert sugar["text"] == ""
                assert sugar["key"] is True
                assert sugar["start"] is True

                page.locator("#comm-toggle").get_by_role("button", name="Soybeans", exact=True).click()
                page.wait_for_selector(".cal-cot table.cal-table")
                fill_cell = page.locator(".cal-cot table.cal-table tbody tr", has_text="United States").locator("td").nth(8)
                fill_cell.hover()
                page.wait_for_selector(".cal-tip")
                tip = page.locator(".cal-tip").inner_text()
                assert "Pod fill" in tip
                assert "Illinois and Iowa" in tip
                assert page.locator(".cal-cot").inner_text().count("Pod fill") == 0

                light_edge = fill_cell.evaluate("el => getComputedStyle(el, '::after').borderTopColor")
                page.locator("button.global-theme-btn", has_text="DARK").click()
                page.wait_for_timeout(150)
                dark_edge = fill_cell.evaluate("el => getComputedStyle(el, '::after').borderTopColor")
                assert light_edge != dark_edge
                assert light_edge not in ("rgba(0, 0, 0, 0)", "transparent")
                assert dark_edge not in ("rgba(0, 0, 0, 0)", "transparent")
            finally:
                browser.close()
    finally:
        httpd.shutdown()


def test_crop_calendar_tooltip_opens_on_phone_tap():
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
                page.wait_for_selector(".cal-cot table.cal-table")
                page.locator("#comm-toggle").get_by_role("button", name="Soybeans", exact=True).click()
                page.wait_for_selector(".cal-cot table.cal-table")
                page.wait_for_timeout(400)
                fill_cell = page.locator(".cal-cot table.cal-table tbody tr", has_text="United States").locator("td").nth(8)
                fill_cell.scroll_into_view_if_needed()
                fill_cell.click()
                page.wait_for_selector(".cal-tip")
                tip = page.locator(".cal-tip").inner_text()
                assert "Pod fill" in tip
                assert "moisture" in tip.lower()
            finally:
                browser.close()
    finally:
        httpd.shutdown()
