"""Accuracy fixes: World ex-China math, Unknown destinations, sugar, cotton, CFTC, YoY tips."""
from __future__ import annotations

import csv
import io
import json
import threading
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from xml.etree.ElementTree import Element, tostring

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _psd_zip(rows):
    text = io.StringIO()
    writer = csv.writer(text)
    writer.writerow(["Commodity_Description", "Country_Name", "Market_Year", "Attribute_Description", "Value"])
    writer.writerows(rows)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("psd.csv", text.getvalue())
    return buf.getvalue()


def _esr_detail(**attrs):
    el = Element("Details")
    defaults = {
        "CommodityName": "ALL WHEAT",
        "CommodityCode": "101",
        "CountryName": "CANADA",
        "PeriodEndingDate": "12/18/2026",
        "MarketingYear": "Jun 2026/May 2027",
        "MarketingYearWeekNumber": "29",
        "NetSales": "1",
        "WeeklyExports": "1",
        "OutstandingSales": "10",
        "AccumulatedExports": "20",
        "TotalCommitment": "30",
        "PreviousMKTYearAccumulatedExports": "18",
        "PreviousMKTYearOutstandingSales": "9",
    }
    defaults.update(attrs)
    el.attrib.update({k: str(v) for k, v in defaults.items()})
    return el


def test_world_ex_china_uses_the_open_economy_formula():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "onWorld && !worldExChina" in page
    assert "worldStu ? ['bs','pr'] : ['bs','pr','im']" in page
    assert "function cottonUseKeys" in page
    assert "World ex-China stocks to use is ending stocks divided by domestic use." not in page
    wheat = json.loads((ROOT / "data" / "psd_data.json").read_text())["Wheat"]
    year = "2026"
    world, china = wheat["World"][year], wheat["China"][year]
    ex = {key: world[key] - china[key] for key in ("bs", "pr", "im", "dc", "ex", "es")}
    assert ex["bs"] + ex["pr"] != ex["bs"] + ex["pr"] + ex["im"]
    assert ex["dc"] != ex["dc"] + ex["ex"]
    open_su = ex["es"] / (ex["dc"] + ex["ex"]) * 100
    closed_su = ex["es"] / ex["dc"] * 100
    assert abs(open_su - closed_su) > 0.1
    world_su = world["es"] / world["dc"] * 100
    assert world_su != open_su


def test_unknown_destination_is_kept_and_reconciles_to_the_summary():
    from scripts.fetch_exports import collect_esr_commodities, destination_kept

    assert destination_kept("UNKNOWN                        ")
    assert destination_kept("CANADA")
    assert not destination_kept("Total Known")
    assert not destination_kept("Total Unknown")
    assert not destination_kept("Total Known and Unknown")
    assert not destination_kept("Optional Origin")
    assert not destination_kept("Exports for Own ACCT")

    details = [
        _esr_detail(CountryName="CANADA", OutstandingSales="10", AccumulatedExports="20", TotalCommitment="30"),
        _esr_detail(CountryName="UNKNOWN                        ", OutstandingSales="4", AccumulatedExports="0", TotalCommitment="4"),
        _esr_detail(CountryName="Total Known", OutstandingSales="10", AccumulatedExports="20", TotalCommitment="30"),
        _esr_detail(CountryName="Total Unknown", OutstandingSales="4", AccumulatedExports="0", TotalCommitment="4"),
        _esr_detail(CountryName="Total Known and Unknown", OutstandingSales="14", AccumulatedExports="20", TotalCommitment="34"),
        _esr_detail(CountryName="Optional Origin", OutstandingSales="0", AccumulatedExports="0", TotalCommitment="0"),
    ]
    result, matched, skipped, _sample = collect_esr_commodities(details)
    assert skipped == 0
    assert "ALL WHEAT" in matched
    countries = result["commodities"]["ALL WHEAT"]["countries"]
    names = {name.strip().upper() for name in countries}
    assert "UNKNOWN" in names
    assert "TOTAL KNOWN" not in names
    assert "TOTAL UNKNOWN" not in names
    total = result["commodities"]["ALL WHEAT"]["total"]
    outstanding = sum(row["outstanding_sales"] for row in countries.values())
    commitment = sum(row["total_commitment"] for row in countries.values())
    assert outstanding == total["outstanding_sales"]
    assert commitment == total["total_commitment"]
    xml = b"<Report>" + b"".join(tostring(el) for el in details) + b"</Report>"
    assert b"UNKNOWN" in xml


def test_live_export_sales_country_rows_include_unknown_and_reconcile():
    book = json.loads((ROOT / "data" / "export_sales.json").read_text())
    checked = 0
    unknown_seen = 0
    for name, comm in book["commodities"].items():
        countries = comm.get("countries") or {}
        total = comm.get("total") or {}
        names = {str(country).strip().upper() for country in countries}
        if any(
            (row.get("outstanding_sales") or 0) != 0 or (row.get("total_commitment") or 0) != 0
            for country, row in countries.items()
            if str(country).strip().upper() == "UNKNOWN"
        ) or "UNKNOWN" in names:
            unknown_seen += 1
        outstanding = sum((row.get("outstanding_sales") or 0) for row in countries.values())
        commitment = sum((row.get("total_commitment") or 0) for row in countries.values())
        assert outstanding == total.get("outstanding_sales"), name
        assert commitment == total.get("total_commitment"), name
        checked += 1
    assert checked >= 8
    assert unknown_seen >= 1


def test_sugar_psd_adds_other_disappearance_into_domestic_use():
    from scripts.fetch_psd import parse_csv_zip

    blob = _psd_zip([
        ("Sugar, Centrifugal", "United States", "2026", "Beginning Stocks", "1995"),
        ("Sugar, Centrifugal", "United States", "2026", "Production", "7729"),
        ("Sugar, Centrifugal", "United States", "2026", "Imports", "3112"),
        ("Sugar, Centrifugal", "United States", "2026", "Human Dom. Consumption", "11155"),
        ("Sugar, Centrifugal", "United States", "2026", "Other Disappearance", "95"),
        ("Sugar, Centrifugal", "United States", "2026", "Exports", "23"),
        ("Sugar, Centrifugal", "United States", "2026", "Ending Stocks", "1563"),
        ("Sugar, Centrifugal", "World", "2026", "Human Dom. Consumption", "100"),
        ("Sugar, Centrifugal", "World", "2026", "Other Disappearance", "7"),
    ])
    result, world_by_country, unmapped, official = {}, {}, {}, {}
    parse_csv_zip(blob, result, world_by_country, unmapped, official)
    us = result["Sugar"]["United States"]["2026"]
    assert us["dc"] == 11155 + 95
    assert us["bs"] + us["pr"] + us["im"] == us["dc"] + us["ex"] + us["es"]
    assert official["Sugar"]["2026"]["dc"] == 107
    assert "Other Disappearance" not in unmapped.get("Sugar", set())


def test_live_sugar_sheets_balance_to_usda_domestic_use():
    sugar = json.loads((ROOT / "data" / "psd_data.json").read_text())["Sugar"]
    checked = 0
    for country, years in sugar.items():
        for year, rec in years.items():
            if not str(year).isdigit() or not isinstance(rec, dict):
                continue
            keys = ("bs", "pr", "im", "dc", "ex", "es")
            if any(rec.get(key) is None for key in keys):
                continue
            assert rec["bs"] + rec["pr"] + rec["im"] == rec["dc"] + rec["ex"] + rec["es"], (country, year)
            checked += 1
    assert checked > 20
    us = sugar["United States"]["2026"]
    assert us["dc"] > 11155


def test_cotton_wasde_and_psd_keep_loss():
    from scripts.fetch_psd import parse_csv_zip
    from scripts.wasde_tables import parse_printed_regions

    text = """
World Cotton Supply and Use 1/
(Million 480-Pound Bales)
Beginning Production Imports Domestic Exports Loss Ending
2025/26 Est.
Stocks Use /2 Stocks
World 75.07 121.81 45.00 121.51 45.97 -0.19 74.60
United States 4.00 13.90 3/ 1.50 12.30 -0.05 4.15
2026/27 Proj.
World Nov 75.64 117.48 44.82 122.75 44.82 -0.20 70.57
Dec 74.60 115.90 45.44 122.90 45.44 -0.13 67.72
United States Nov 4.15 13.18 0.01 1.40 12.30 -0.07 3.70
Dec 4.15 12.65 0.01 1.30 12.50 0.00 3.00
"""
    parsed = parse_printed_regions(text)["Cotton"]
    assert parsed["World"]["2025"]["loss"] == -190
    assert parsed["United States"]["2025"]["loss"] == -50
    assert parsed["World"]["2026"]["loss"] == -130
    assert parsed["World"]["prior"]["loss"] == -200
    assert parsed["United States"]["2026"]["loss"] == 0
    assert parsed["United States"]["prior"]["loss"] == -70

    blob = _psd_zip([
        ("Cotton", "United States", "2025", "Beginning Stocks", "4000"),
        ("Cotton", "United States", "2025", "Production", "13897"),
        ("Cotton", "United States", "2025", "Imports", "0"),
        ("Cotton", "United States", "2025", "Domestic Use", "1500"),
        ("Cotton", "United States", "2025", "Exports", "12300"),
        ("Cotton", "United States", "2025", "Loss", "-53"),
        ("Cotton", "United States", "2025", "Ending Stocks", "4150"),
    ])
    result, world_by_country, unmapped, official = {}, {}, {}, {}
    parse_csv_zip(blob, result, world_by_country, unmapped, official)
    us = result["Cotton"]["United States"]["2025"]
    assert us["loss"] == -53
    assert us["dc"] == 1500
    assert us["bs"] + us["pr"] + us["im"] == us["dc"] + us["ex"] + us["loss"] + us["es"]
    assert "Loss" not in unmapped.get("Cotton", set())
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "{type:'row', key:'loss', label:'Loss'}" in page
    assert "cottonUseKeys(worldStu, isCotton)" in page


def test_live_cotton_sheets_balance_when_loss_is_included():
    cotton = json.loads((ROOT / "data" / "psd_data.json").read_text())["Cotton"]
    checked = 0
    for country, years in cotton.items():
        for year, rec in years.items():
            if not str(year).isdigit() or not isinstance(rec, dict):
                continue
            keys = ("bs", "pr", "im", "dc", "ex", "es", "loss")
            if any(rec.get(key) is None for key in keys):
                continue
            supply = rec["bs"] + rec["pr"] + rec["im"]
            use = rec["dc"] + rec["ex"] + rec["loss"] + rec["es"]
            assert abs(supply - use) <= 50, (country, year, supply, use)
            checked += 1
    assert checked > 20
    us = cotton["United States"]["2026"]
    assert "loss" in us
    world = cotton["World"]["2026"]
    assert "loss" in world


def test_cftc_change_column_header_is_chg():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "{label:'Position', cols:['Net','Chg']}" in page
    assert "{label:'Position', cols:['Net','Wk']}" not in page
    assert "['Market','Net position','Change in net'" in page


def test_abs_canola_and_palm_yoy_tooltips_are_calendar_year():
    desk = (ROOT / "js" / "desk.js").read_text(encoding="utf-8")
    assert "This calendar-year cumulative versus last year's cumulative." in desk
    assert "startMonth===1" in desk
    assert 'Month\', \'Tonnes\', "This calendar-year cumulative versus last year\'s cumulative."' in desk
    palm = desk.split("function renderPalm()", 1)[1].split("function bindPalmMetric", 1)[0]
    assert "This calendar-year cumulative versus last year's cumulative." in palm
    assert "This marketing-year cumulative versus last year's cumulative." not in palm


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
    pytest.skip(f"Chromium is not installed: {last}")


def test_world_ex_china_sheet_prints_open_economy_totals():
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    wheat = json.loads((ROOT / "data" / "psd_data.json").read_text())["Wheat"]
    year = "2026"
    world, china = wheat["World"][year], wheat["China"][year]
    ex = {key: world[key] - china[key] for key in ("bs", "pr", "im", "dc", "ex", "es")}
    httpd = _server()
    try:
        with sync_playwright() as playwright:
            browser = _launch(playwright)
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.add_init_script("sessionStorage.setItem('pw-ok','1')")
                page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/index.html", wait_until="networkidle")
                page.locator("#comm-toggle").get_by_role("button", name="Wheat", exact=True).click()
                page.locator("#balance-toggle").get_by_role("button", name="World", exact=True).click()
                page.wait_for_selector("#world-scope")
                page.locator("#world-scope").get_by_role("button", name="World ex-China", exact=True).click()
                page.wait_for_selector("#balance-sheet table")
                sheet = page.evaluate(
                    """() => {
                      const rows = [...document.querySelectorAll('#balance-sheet table tr')];
                      const latest = [...document.querySelectorAll('#balance-sheet table thead th')].findIndex(th => th.classList.contains('latest'));
                      const cell = label => {
                        const row = rows.find(tr => tr.children[0] && tr.children[0].textContent.replace('▸','').trim() === label);
                        return row ? row.children[latest].textContent.trim() : null;
                      };
                      return {
                        title: document.querySelector('.bal-panel .panel-title').textContent.trim(),
                        supply: cell('Total supply'),
                        use: cell('Total use'),
                        stu: cell('Stocks to use'),
                      };
                    }"""
                )
                assert sheet["title"] == "World ex-China"
                assert sheet["supply"] == f"{ex['bs'] + ex['pr'] + ex['im']:,}"
                assert sheet["use"] == f"{ex['dc'] + ex['ex']:,}"
                stu = ex["es"] / (ex["dc"] + ex["ex"]) * 100
                assert sheet["stu"] == f"{stu:.1f}%"
                page.locator("#world-scope").get_by_role("button", name="World", exact=True).click()
                page.wait_for_selector("#balance-sheet table")
                world_sheet = page.evaluate(
                    """() => {
                      const rows = [...document.querySelectorAll('#balance-sheet table tr')];
                      const latest = [...document.querySelectorAll('#balance-sheet table thead th')].findIndex(th => th.classList.contains('latest'));
                      const cell = label => {
                        const row = rows.find(tr => tr.children[0] && tr.children[0].textContent.replace('▸','').trim() === label);
                        return row ? row.children[latest].textContent.trim() : null;
                      };
                      return {supply: cell('Total supply'), use: cell('Total use'), stu: cell('Stocks to use')};
                    }"""
                )
                assert world_sheet["supply"] == f"{world['bs'] + world['pr']:,}"
                assert world_sheet["use"] == f"{world['dc']:,}"
                world_stu = world["es"] / world["dc"] * 100
                assert world_sheet["stu"] == f"{world_stu:.1f}%"
            finally:
                browser.close()
    finally:
        httpd.shutdown()


def test_cftc_chg_header_on_desktop_phone_and_print():
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    httpd = _server()
    try:
        with sync_playwright() as playwright:
            browser = _launch(playwright)
            try:
                for width in (1280, 390):
                    page = browser.new_page(viewport={"width": width, "height": 900})
                    page.add_init_script("sessionStorage.setItem('pw-ok','1')")
                    page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/index.html", wait_until="networkidle")
                    page.locator("button.page-tab[data-page=cftc]").click()
                    page.wait_for_selector("#cftc-root table.cftc-table")
                    headers = page.evaluate(
                        """() => [...document.querySelectorAll('#cftc-root table.cftc-table thead th')].map(th => th.textContent.trim())"""
                    )
                    assert "Chg" in headers
                    assert "Wk" not in headers
                    page.close()
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.add_init_script("sessionStorage.setItem('pw-ok','1')")
                page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/index.html", wait_until="networkidle")
                page.locator("button.page-tab[data-page=cftc]").click()
                page.locator("#cftc-print").click()
                page.wait_for_selector(".cftc-print-table")
                print_headers = page.evaluate(
                    """() => [...document.querySelectorAll('.cftc-print-table thead th')].map(th => th.textContent.trim())"""
                )
                assert "Wk" not in print_headers
                assert "Change in net" in print_headers
            finally:
                browser.close()
    finally:
        httpd.shutdown()


def test_palm_and_abs_yoy_cells_use_calendar_year_hover():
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
                page.locator("#comm-toggle").get_by_role("button", name="Vegoils", exact=True).click()
                page.wait_for_selector(".palm-panel table tbody tr")
                palm_tip = page.evaluate(
                    """() => {
                      const row = document.querySelector('.palm-panel table tbody tr');
                      const cell = row && row.querySelector('td:last-child');
                      return cell ? cell.getAttribute('title') : null;
                    }"""
                )
                assert palm_tip == "This calendar-year cumulative versus last year's cumulative."
                page.locator("#comm-toggle").get_by_role("button", name="Canola", exact=True).click()
                page.locator("#comm-exports .demand-items").get_by_role("button", name="Australia exports", exact=True).click()
                page.wait_for_selector('.demand-view[data-item="australia"] table tbody tr')
                abs_tip = page.evaluate(
                    """() => {
                      const view = document.querySelector('.demand-view[data-item="australia"]:not(.is-off)')
                        || document.querySelector('.demand-view[data-item="australia"]');
                      const row = view && view.querySelector('table tbody tr');
                      const cell = row && row.querySelector('td:last-child');
                      return cell ? cell.getAttribute('title') : null;
                    }"""
                )
                assert abs_tip == "This calendar-year cumulative versus last year's cumulative."
            finally:
                browser.close()
    finally:
        httpd.shutdown()
