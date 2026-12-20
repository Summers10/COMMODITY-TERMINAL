"""Parsers for the weather glance. No network."""
from datetime import date, timedelta
from pathlib import Path
import re
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest

from scripts.fetch_weather import (
    REGIONS,
    build_station,
    parse_enso_status,
    parse_nino_week,
    parse_usdm_csv,
    pct_of_normal,
)

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "index.html").read_text(encoding="utf-8")


def test_research_stations_are_the_kept_set():
    labels = [r[1] for r in REGIONS]
    regions = [r[2] for r in REGIONS]
    assert len(labels) == len(set(labels))
    assert len(regions) == len(set(regions))
    for banned in ("Varginha, MG", "Ribeirão Preto, SP", "Daloa, CI", "York, NE", "Rio Verde, GO", "Pekanbaru, Riau ID", "Grande Prairie, AB", "Regina, SK"):
        assert banned not in labels
    for required in ("Iowa", "Mato Grosso", "Paraná", "Rio Grande do Sul", "Buenos Aires", "Córdoba", "Santa Fe", "Saskatchewan", "France", "Poland", "Russia South", "Russia Volga", "Western Australia", "South Australia"):
        assert required in regions
    assert {r[0] for r in REGIONS}.isdisjoint({"Coffee", "Sugar", "Cocoa"})


def test_nino_week_reads_the_latest_anomaly():
    text = """
                Nino1+2      Nino3        Nino34        Nino4
 Week          SST SSTA     SST SSTA     SST SSTA     SST SSTA
 02SEP1981     20.6-0.1     24.8-0.1     26.5-0.2     28.3-0.3
 11NOV2026     27.1 5.4     29.4 4.3     29.9 3.2     29.9 1.3
"""
    assert parse_nino_week(text) == ("2026-11-11", 3.2)


def test_enso_status_is_the_alert_line():
    page = "<p>ENSO Alert System Status: El Niño Advisory &nbsp; Synopsis: something</p>"
    assert parse_enso_status(page) == "El Niño Advisory"


def test_usdm_d1_is_the_cumulative_percent_and_the_weekly_change():
    text = (
        "MapDate,StateAbbreviation,None,D0,D1,D2,D3,D4,ValidStart,ValidEnd,StatisticFormatID\n"
        "20261117,ND,40,60,22.5,10,1,0,2026-11-17,2026-11-23,1\n"
        "20261110,ND,42,58,25.0,11,1,0,2026-11-10,2026-11-16,1\n"
    )
    got = parse_usdm_csv(text)
    assert got["code"] == "ND"
    assert got["d1_pct"] == 22.5
    assert got["change"] == -2.5
    assert got["week"] == "2026-11-17"


def test_station_stores_high_and_low_for_each_window():
    today = date.today()
    series = {}
    for offset, tmax, tmin in ((-1, 20, 8), (1, 24, 11), (8, 5, -2)):
        series[(today + timedelta(days=offset)).isoformat()] = {"tmax": tmax, "tmin": tmin, "precip": 1}
    got = build_station(
        ("Canada", "Test", "Test region", 50.0, -100.0, None),
        series,
        {},
        {"outlook_temp_dep_c": None, "outlook_precip_pct_normal": None},
    )
    assert got["temp_7d_hi_c"] == 20
    assert got["temp_7d_lo_c"] == 8
    assert got["temp_fc_1_7_hi_c"] == 24
    assert got["temp_fc_1_7_lo_c"] == 11
    assert got["temp_fc_8_14_hi_c"] == 5
    assert got["temp_fc_8_14_lo_c"] == -2


def test_page_shows_high_low_and_millimetres_not_the_14_day_column():
    page = PAGE
    assert "temp_fc_1_7_hi_c" in page
    assert "temp_7d_hi_c" in page
    assert "fmtMm(d.precip_90d_mm)" in page
    assert "fmtMm(d.precip_fc_1_7_mm)" in page
    assert "cols:['Hi / lo']" not in page
    assert "Legend and method" not in page
    assert "outlook_temp_dep_c" in page


def _weather_builder():
    start = PAGE.index("function buildWeatherTable")
    end = PAGE.index("function weatherContextLines")
    return PAGE[start:end]


def test_weather_sections_put_precipitation_before_temperature():
    builder = _weather_builder()
    assert "cols:['90D mm','30D mm','7D']" in builder
    assert "cols:['mm','Hi/lo']" in builder
    assert builder.count("cols:['mm','Hi/lo']") == 2
    assert "cols:['Precip','Temp']" in builder
    assert "cols:['Hi/lo','mm']" not in builder
    assert "cols:['Temp','Precip']" not in builder
    hist = builder.index("fmtMm(d.precip_90d_mm)")
    hist_temp = builder.index("fmtHiLo(d.temp_7d_hi_c, d.temp_7d_lo_c)")
    fc17_mm = builder.index("fmtMm(d.precip_fc_1_7_mm)")
    fc17_temp = builder.index("fmtHiLo(d.temp_fc_1_7_hi_c, d.temp_fc_1_7_lo_c)")
    fc814_mm = builder.index("fmtMm(d.precip_fc_8_14_mm)")
    fc814_temp = builder.index("fmtHiLo(d.temp_fc_8_14_hi_c, d.temp_fc_8_14_lo_c)")
    outlook_precip = builder.index("fmtPctNormal(d.outlook_precip_pct_normal)")
    outlook_temp = builder.index("fmtTempDep(d.outlook_temp_dep_c)")
    assert hist < hist_temp < fc17_mm < fc17_temp < fc814_mm < fc814_temp < outlook_precip < outlook_temp
    assert 'class="grp-l ${wxPrecipClass(d.precip_fc_1_7_pct_normal)}"' in builder
    assert 'class="grp-l ${wxPrecipClass(d.precip_fc_8_14_pct_normal)}"' in builder
    assert 'class="grp-l ${wxPrecipClass(d.outlook_precip_pct_normal)}"' in builder
    assert 'class="grp-l ${wxTempClass(d.temp_dep_fc_1_7_c' not in builder
    assert 'class="grp-l ${wxTempClass(d.temp_dep_fc_8_14_c' not in builder
    assert 'class="grp-l ${wxTempClass(d.outlook_temp_dep_c' not in builder
    assert "Forecast days 1 to 7. Precip is millimetres" in builder
    assert "Forecast days 8 to 14. Precip is millimetres" in builder
    assert "Precip then temperature, both as departure from normal" in builder
    assert "fmtHiLo" in builder and "fmtMm" in builder
    assert "fmtPctNormal(d.outlook_precip_pct_normal)" in builder
    assert "fmtTempDep(d.outlook_temp_dep_c)" in builder


def test_percent_of_normal_does_not_invent_a_value():
    assert pct_of_normal(None, 10) is None
    assert pct_of_normal(10, 0) is None
    assert pct_of_normal(15, 10) == 150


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
    pytest.skip(f"Chromium is not installed for weather layout tests: {last}")


def test_rendered_weather_table_keeps_precip_then_temp_at_1280():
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
                page.locator("#cal-cot-toggle").get_by_role("button", name="Weather", exact=True).click()
                page.wait_for_selector(".cal-cot .weather-table")
                page.locator('.global-theme-btn[data-t="dark"]').click()
                page.wait_for_function("() => document.body.classList.contains('dark')")
                page.wait_for_function(
                    "() => getComputedStyle(document.body).backgroundColor === 'rgb(17, 20, 24)'"
                )
                rendered = page.evaluate(
                    """() => {
                      const table = document.querySelector('.cal-cot .weather-table');
                      const groupHeads = [...table.querySelectorAll('thead tr:first-child th')].map(th => th.textContent.trim());
                      const colHeads = [...table.querySelectorAll('thead tr:nth-child(2) th')].map(th => th.textContent.trim());
                      const firstData = [...table.querySelectorAll('tbody tr')].find(tr => !tr.classList.contains('cftc-row-section'));
                      const cells = firstData ? [...firstData.querySelectorAll('td')].map(td => ({
                        text: td.textContent.trim(),
                        cls: td.className,
                        title: (td.querySelector('.na') && td.querySelector('.na').getAttribute('title')) || td.getAttribute('title') || ''
                      })) : [];
                      const missing = [...table.querySelectorAll('.na')].map(el => ({
                        text: el.textContent.trim(),
                        title: el.getAttribute('title') || '',
                        color: getComputedStyle(el).color
                      }));
                      const grp = [...table.querySelectorAll('thead tr:nth-child(2) th')].map(th => th.classList.contains('grp-l'));
                      return {
                        groupHeads,
                        colHeads,
                        cells,
                        missing,
                        grp,
                        scroll: document.documentElement.scrollWidth <= 1280,
                        tableRight: Math.round(table.getBoundingClientRect().right),
                        dark: document.body.classList.contains('dark'),
                        bg: getComputedStyle(document.body).backgroundColor
                      };
                    }"""
                )
                assert rendered["groupHeads"][:2] == ["Region", "Share"]
                assert rendered["groupHeads"][2] == "Historical"
                assert rendered["groupHeads"][3] == "Days 1–7"
                assert rendered["groupHeads"][4] == "Days 8–14"
                assert rendered["groupHeads"][5].startswith("SEAS5")
                assert rendered["colHeads"] == ["90D mm", "30D mm", "7D", "mm", "Hi/lo", "mm", "Hi/lo", "Precip", "Temp"]
                assert rendered["grp"] == [True, False, False, True, False, True, False, True, False]
                assert rendered["scroll"] is True
                assert rendered["tableRight"] <= 1280
                assert rendered["dark"] is True
                assert rendered["bg"] == "rgb(17, 20, 24)"
                # Historical 90D/30D are millimetres; 7D and both forecast windows are hi/lo.
                assert re.fullmatch(r"-?\d+|—", rendered["cells"][2]["text"])
                assert "/" in rendered["cells"][4]["text"] or rendered["cells"][4]["text"] == "—"
                assert re.fullmatch(r"-?\d+|—", rendered["cells"][5]["text"])
                assert "/" in rendered["cells"][6]["text"] or rendered["cells"][6]["text"] == "—"
                assert re.fullmatch(r"-?\d+|—", rendered["cells"][7]["text"])
                assert "/" in rendered["cells"][8]["text"] or rendered["cells"][8]["text"] == "—"
                # Long-range stays departure from normal: precip percent, then signed temperature.
                precip_lr = rendered["cells"][9]["text"]
                temp_lr = rendered["cells"][10]["text"]
                assert precip_lr == "—" or precip_lr.endswith("%") or precip_lr == ">500%"
                assert temp_lr == "—" or "°C" in temp_lr
                for miss in rendered["missing"]:
                    assert miss["text"] == "—"
                    assert miss["title"] == "Not available"
                    assert miss["color"] == "rgb(141, 132, 120)"
            finally:
                browser.close()
    finally:
        httpd.shutdown()
