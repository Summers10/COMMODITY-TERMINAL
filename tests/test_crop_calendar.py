"""Crop calendar keeps P and H, marks the key window, and puts weather notes in tooltips."""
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
    assert "fillMark:'F'" in PAGE
    assert "fillMark:'S'" in PAGE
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
          return {
            text: cell.textContent.trim(),
            tip: cell.getAttribute('data-cal-tip') || '',
            fill: cell.classList.contains('cal-fill'),
            overlap: cell.classList.contains('cal-fill-overlap'),
            bg: getComputedStyle(cell).backgroundColor
          };
        }""",
        [origin, month_index],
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
                      return {
                        key: row.section+'|'+row.origin,
                        fill: row.fill || [],
                        missing,
                        regions: watch.regions || '',
                        maxLines: Math.max(...tips.map(t => t.split('\\n').length), 0),
                        hasFill: !!(row.fill && row.fill.length)
                      };
                    })"""
                )
                assert len(coverage) == 41
                for row in coverage:
                    assert row["hasFill"], row["key"]
                    assert row["missing"] == [], row
                    assert row["regions"], row["key"]
                    assert row["maxLines"] <= 4, row

                page.locator("#comm-toggle").get_by_role("button", name="Soybeans", exact=True).click()
                page.wait_for_selector(".cal-cot table.cal-table")
                us_fill = _calendar_state(page, "United States", 8)
                assert us_fill["text"] == "F"
                assert us_fill["fill"] is True
                assert "Pod fill" in us_fill["tip"]
                assert "moisture" in us_fill["tip"].lower()
                assert "Illinois and Iowa" in us_fill["tip"]
                us_plant = _calendar_state(page, "United States", 5)
                assert us_plant["text"] == "P"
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
                brazil_overlap = _calendar_state(page, "Brazil", 12)
                assert brazil_overlap["text"] == "P"
                assert brazil_overlap["overlap"] is True

                page.locator("#comm-toggle").get_by_role("button", name="Canola", exact=True).click()
                page.wait_for_selector(".cal-cot table.cal-table")
                canola = _calendar_state(page, "Canada", 7)
                assert canola["text"] == "F"
                assert "30°C" in canola["tip"]
                assert "Saskatchewan and Alberta" in canola["tip"]

                page.locator("#comm-toggle").get_by_role("button", name="Soybeans", exact=True).click()
                page.wait_for_selector(".cal-cot table.cal-table")
                fill_cell = page.locator(".cal-cot table.cal-table tbody tr", has_text="United States").locator("td").nth(8)
                fill_cell.hover()
                page.wait_for_selector(".cal-tip")
                tip = page.locator(".cal-tip").inner_text()
                assert "Pod fill" in tip
                assert "Illinois and Iowa" in tip
                assert page.locator(".cal-cot").inner_text().count("Pod fill") == 0

                light_bg = fill_cell.evaluate("el => getComputedStyle(el).backgroundColor")
                page.locator("button.global-theme-btn", has_text="DARK").click()
                page.wait_for_timeout(150)
                dark_bg = fill_cell.evaluate("el => getComputedStyle(el).backgroundColor")
                assert light_bg != dark_bg
                assert light_bg not in ("rgba(0, 0, 0, 0)", "transparent")
                assert dark_bg not in ("rgba(0, 0, 0, 0)", "transparent")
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
