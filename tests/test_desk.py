"""Parsers for the crush, ethanol, palm, and processing files. No network."""
from pathlib import Path

import pytest

from scripts.desk_parse import (
    absorb,
    eia_changes,
    pace_vs_forecast,
    parse_fats_oils,
    parse_grain_crushings,
    parse_state_production,
    parse_wasde_us,
    soy_tons_to_million_bu,
)

FATS = """
Released December 1, 2026, by the National Agricultural Statistics Service
(NASS), Agricultural Statistics Board, United States Department of Agriculture.

Soybean Crushing, Production, Consumption and Stocks - United States: October 2026 with Comparisons
------------------------------------------------------------------------------------------------------------
 Item :October 2025 :September 2026 : October 2026
------------------------------------------------------------------------------------------------------------
Crush :
Soybeans crushed........................................tons: 7,090,382 5,964,861 7,134,098
Crude oil produced..............................1,000 pounds: 2,740,993 2,309,806 2,808,800
Cake and meal produced..................................tons: 5,218,441 4,360,140 5,145,519
 For animal feed.......................................tons: 5,148,922 4,297,168 5,078,136
Stocks :
Cake and meal on hand end of month......................tons: 345,312 300,498 441,021
Crude oil on hand end of month..................1,000 pounds: 1,357,635 1,068,795 1,378,816
 Crusher.......................................1,000 pounds: 764,046 565,130 687,625
------------------------------------------------------------------------------------------------------------
Soybean Crushing - Regional: October 2026 with Comparisons
"""

CRUSH = """
Released December 1, 2026, by the National Agricultural Statistics Service.

Dry and Wet Mill, Corn Consumed - United States: October 2026 with Comparisons
------------------------------------------------------------------------------------------------------------
 Purpose : October 2025 :September 2026 : October 2026
------------------------------------------------------------------------------------------------------------
 : 1,000 bushels
Consumed for alcohol production :
 Beverage alcohol .........................................: 3,511 3,311 3,695
 Fuel alcohol .............................................: 474,949 444,718 482,217
 Dry mill ...............................................: 439,460 410,690 442,881
 Wet mill ...............................................: 35,489 34,028 39,336
------------------------------------------------------------------------------------------------------------
Dry and Wet Mill, Co-products and Products Produced
"""

WASDE = """
                                WASDE - 678 - 12                   December 2026
                  U.S. Feed Grain and Corn Supply and Use  1/
CORN
Area Harvested                    83.0          90.9          88.5          88.5
Yield per Harvested Acre         179.3         186.5         179.6         179.6
Ethanol & by-products 3/          5437          5548          5650          5650
        U.S. Soybeans and Products Supply and Use (Domestic Measure)  1/
SOYBEANS
Area Harvested                    86.2          80.4          85.9          85.9
Yield per Harvested Acre          50.7          53.0          53.3          53.3
Crushings                         2445          2646          2780          2760
SOYBEAN OIL
Production 4/                    29218         30576         32945         32885
SOYBEAN MEAL
Production 4/                    58443         62590         65800         65543
U.S. Sugar Supply and Use
"""


def test_fats_oils_october_2026_matches_the_release():
    parsed = parse_fats_oils(FATS)
    assert parsed["release"] == "2026-12-01"
    crush = dict(parsed["rows"]["crush_tons"])
    assert crush["2026-10"] == 7134098
    assert crush["2026-09"] == 5964861
    assert crush["2025-10"] == 7090382
    assert dict(parsed["rows"]["oil_klb"])["2026-10"] == 2808800
    assert dict(parsed["rows"]["meal_tons"])["2026-10"] == 5145519
    assert dict(parsed["rows"]["meal_stocks_tons"])["2026-10"] == 441021
    assert dict(parsed["rows"]["oil_stocks_klb"])["2026-10"] == 1378816
    # The animal-feed sub-line is not the meal total.
    assert soy_tons_to_million_bu(7134098) == 7134098 * 2000 / 60 / 1_000_000


def test_a_later_release_replaces_the_same_month():
    store = {}
    absorb(store, parse_fats_oils(FATS))
    revised = FATS.replace("7,134,098", "7,200,000").replace("December 1, 2026", "January 2, 2027")
    absorb(store, parse_fats_oils(revised))
    assert store["crush_tons"]["2026-10"]["value"] == 7200000
    assert store["crush_tons"]["2026-10"]["release"] == "2027-01-02"


def test_fuel_alcohol_is_the_total_not_the_mill_split():
    parsed = parse_grain_crushings(CRUSH)
    vals = dict(parsed["rows"]["fuel_alcohol_kbu"])
    assert vals["2026-10"] == 482217
    assert vals["2026-09"] == 444718
    assert vals["2025-10"] == 474949


def test_wasde_678_current_column():
    got = parse_wasde_us(WASDE)
    assert got["wasde"] == 678
    assert got["month"] == "December"
    assert got["crush_m_bu"] == 2760
    assert got["crush_prior_m_bu"] == 2780
    assert got["ethanol_m_bu"] == 5650
    assert got["corn_yield_bu"] == 179.6
    assert got["corn_area_m_ac"] == 88.5
    assert got["soy_yield_bu"] == 53.3
    assert got["oil_m_lb"] == 32885
    assert got["meal_k_st"] == 65543


def test_pace_uses_only_complete_published_years():
    # September-start year. October is month 2. 2022 is missing October, so it is not used.
    series = {}
    for year, sep, oct_, full_rest in (
        (2019, 10, 10, 80),
        (2020, 20, 20, 160),
        (2021, 10, 30, 60),
        (2022, 10, None, 80),
        (2023, 15, 15, 70),
    ):
        series[f"{year}-09"] = {"value": sep}
        if oct_ is not None:
            series[f"{year}-10"] = {"value": oct_}
        # Fill November-August so the full year exists when October exists.
        rest_months = [11, 12, 1, 2, 3, 4, 5, 6, 7, 8]
        each = full_rest / len(rest_months)
        y = year
        for month in rest_months:
            if month == 1:
                y = year + 1
            series[f"{y:04d}-{month:02d}"] = {"value": each}
    series["2024-09"] = {"value": 12}
    series["2024-10"] = {"value": 18}
    got = pace_vs_forecast(series, "2024-10", 100, start_month=9, n_years=5)
    assert got["ytd"] == 30
    assert "2022/23" not in got["share_years"]
    assert got["share_years"] == ["2023/24", "2021/22", "2020/21", "2019/20"]
    assert got["forecast"] == 100
    assert got["implied"] is not None
    assert got["vs_forecast"] == got["implied"] - 100


def test_pace_is_missing_when_the_year_to_date_has_a_gap():
    series = {"2024-10": {"value": 10}, "2023-09": {"value": 5}, "2023-10": {"value": 5}}
    for month in range(11, 13):
        series[f"2023-{month:02d}"] = {"value": 1}
    for month in range(1, 9):
        series[f"2024-{month:02d}"] = {"value": 1}
    got = pace_vs_forecast(series, "2024-10", 100)
    assert got["ytd"] is None
    assert got["implied"] is None


def test_mpob_summary_reads_the_published_months():
    from scripts.fetch_palm import parse_mpob_html
    html = """
    <table>
    <tr><td></td><td>Dec 25</td><td>Jan 26</td><td>Feb</td><td>Oct (r)</td><td>Nov (p)</td></tr>
    <tr><td>PRODUCTION (TONNES)</td></tr>
    <tr><td>Crude Palm Oil</td><td>1,829,549</td><td>1,576,013</td><td>1,284,881</td><td>2,153,701</td><td>1,879,567</td></tr>
    <tr><td>Palm Kernel</td><td>1</td><td>2</td><td>3</td><td>4</td><td>5</td></tr>
    <tr><td>CLOSING STOCK (TONNES)</td></tr>
    <tr><td>Palm Oil</td><td>3,051,147</td><td>2,814,199</td><td>2,702,296</td><td>3,622,689</td><td>3,701,182</td></tr>
    <tr><td>EXPORT (TONNES)</td></tr>
    <tr><td>Palm Oil</td><td>1,331,850</td><td>1,453,143</td><td>1,075,944</td><td>1,712,053</td><td>1,431,132</td></tr>
    <tr><td>IMPORT (TONNES)</td></tr>
    <tr><td>Palm Oil (CPO+PPO)</td><td>33,292</td><td>37,224</td><td>76,276</td><td>26,227</td><td>16,890</td></tr>
    </table>
    """
    got = parse_mpob_html(html, 2026)
    assert got["production"]["2026-11"] == 1879567
    assert got["production"]["2025-12"] == 1829549
    assert got["production"]["2026-02"] == 1284881
    assert got["stocks"]["2026-11"] == 3701182
    assert got["exports"]["2026-01"] == 1453143
    assert got["imports"]["2026-11"] == 16890
    assert "2026-11" not in got["production"] or got["production"]["2026-11"] != 5


def test_eia_week_change_is_the_published_levels():
    rows = [("2025-12-05", 1000.0), ("2026-11-27", 1142.0), ("2026-12-04", 1170.0)]
    got = eia_changes(rows)
    assert got["week"] == "2026-12-04"
    assert got["prior"] == 1142
    assert got["wow"] == 28
    assert got["year_ago_week"] == "2025-12-05"
    assert got["year_ago"] == 1000
    assert got["yoy"] == 170
    assert got["avg4"] is None


def test_state_table_from_the_published_layout():
    state = """
Corn Area Planted for All Purposes and Harvested for Grain, Yield, and Production -
States and United States: 2023-2025 (continued)
                 :   2023    :   2024    :   2025    :   2023    :   2024    :   2025
                 :  ----------- bushels ----------    ---------- 1,000 bushels ---------
Iowa ............:   201.0       211.0       210.0     2,522,550   2,626,950   2,772,000
Illinois ........:   206.0       217.0       214.0     2,276,300   2,311,050   2,354,000
United States ...:   177.3       179.3       186.5    15,340,520  14,891,756  17,020,549
-----------------------------------------------------------------------------------------
"""
    rows = parse_state_production(state, "Corn Area Planted")
    assert rows["rows"]["Iowa"]["production_k_bu"] == 2772000
    assert rows["rows"]["United States"]["year"] == 2025


def test_mpob_table_is_a_month_over_month_history():
    """The Vegoils page shows one MPOB metric at a time. The closing-stocks chart is gone."""
    root = Path(__file__).resolve().parents[1]
    desk = (root / "js" / "desk.js").read_text()
    html = (root / "index.html").read_text()
    palm = (root / "data" / "palm.json").read_text()
    assert "id=\"palm-metric\"" in desk
    assert 'panel-title">MPOB Malaysia</span>${toggle}<span class="hdr-end">${prov}' in desk
    assert "Closing stocks" in desk
    assert "drawPalmStocks" not in desk
    assert "palm-chart" not in desk
    assert "#palm-chart" not in html
    assert "2026-11" in palm


def test_mpob_closing_stocks_keep_cumulative_blank_and_compute_monthly_yoy():
    """Closing stocks are a level, so cumulative columns stay blank. YoY uses the same month last year."""
    import json
    import subprocess
    root = Path(__file__).resolve().parents[1]
    palm = json.loads((root / "data" / "palm.json").read_text(encoding="utf-8"))
    for key in ("production", "exports", "imports", "stocks"):
        months = sorted(palm["series"][key])
        assert months[0] <= "2025-11" and months[-1] >= "2026-11"
        assert "2025-11" in palm["series"][key] and "2026-11" in palm["series"][key]
        assert "2025-12" in palm["series"][key]
    proc = subprocess.run(
        ["node", "-e", r"""
const api = require('./js/desk.js');
const palm = JSON.parse(require('fs').readFileSync('data/palm.json','utf8'));
function points(key){
  const series = palm.series[key] || {};
  return Object.keys(series).sort().map(period => ({period, value: series[period]==null ? null : Number(series[period])}));
}
const stocks = api.historyRows(points('stocks'), 1, false, 0, 'Tonnes, as published by MPOB.', true);
const production = api.historyRows(points('production'), 1, false, 0, 'Tonnes, as published by MPOB.', false);
const hole = api.historyRows([
  {period:'2026-01', value:10},
  {period:'2025-12', value:9}
], 1, false, 0, '', true);
process.stdout.write(JSON.stringify({
  stocksLatest: stocks[0],
  stocksJan: stocks[stocks.length-1],
  stocksBlankYtd: stocks.every(r => r.ytd==null && r.lyYtd==null),
  stocksHaveYoy: stocks.every(r => r.yoy!=null && r.ly!=null),
  productionLatest: production[0],
  productionJan: production[production.length-1],
  hole: hole[0],
  prevDec: api.deskPrevMonth('2026-01')
}));
"""],
        cwd=root, check=True, capture_output=True, text=True,
    )
    got = json.loads(proc.stdout)
    stocks = palm["series"]["stocks"]
    latest = got["stocksLatest"]
    assert latest["label"] == "Nov 2026"
    assert latest["value"] == stocks["2026-11"]
    assert latest["ly"] == stocks["2025-11"]
    assert latest["ytd"] is None and latest["lyYtd"] is None
    assert abs(latest["yoy"] - (stocks["2026-11"] - stocks["2025-11"]) / stocks["2025-11"] * 100) < 1e-9
    assert latest["prev"] == stocks["2026-10"]
    jan = got["stocksJan"]
    assert jan["label"] == "Jan 2026"
    assert jan["ly"] == stocks["2025-01"]
    assert jan["prev"] == stocks["2025-12"]
    assert abs(jan["yoy"] - (stocks["2026-01"] - stocks["2025-01"]) / stocks["2025-01"] * 100) < 1e-9
    assert got["stocksBlankYtd"] is True
    assert got["stocksHaveYoy"] is True
    prod = palm["series"]["production"]
    production = got["productionLatest"]
    ytd = sum(prod[f"2026-{m:02d}"] for m in range(1, 12))
    ly_ytd = sum(prod[f"2025-{m:02d}"] for m in range(1, 12))
    assert production["ytd"] == ytd
    assert production["lyYtd"] == ly_ytd
    assert abs(production["yoy"] - (ytd - ly_ytd) / ly_ytd * 100) < 1e-9
    assert got["productionJan"]["prev"] == prod["2025-12"]
    assert got["hole"]["ly"] is None and got["hole"]["yoy"] is None
    assert got["hole"]["ytd"] is None
    assert got["prevDec"] == "2025-12"
    desk = (root / "js" / "desk.js").read_text(encoding="utf-8")
    assert "Cumulative stocks are left blank" in desk
    assert "This month versus the same month last year, from the published levels." in desk


def test_mpob_table_shows_stocks_yoy_at_1280():
    """Every MPOB toggle view fills YoY from published months, and stocks keep cumulative dashes."""
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright
    import threading
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    root = Path(__file__).resolve().parents[1]
    handler = partial(SimpleHTTPRequestHandler, directory=str(root))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as playwright:
            import shutil
            chrome = shutil.which("google-chrome") or shutil.which("chromium")
            browser = playwright.chromium.launch(**({"executable_path": chrome, "headless": True} if chrome else {"headless": True}))
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.add_init_script("sessionStorage.setItem('pw-ok','1')")
                page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/index.html", wait_until="networkidle")
                page.locator("#comm-toggle").get_by_role("button", name="Vegoils", exact=True).click()
                page.wait_for_selector("#palm-metric")
                page.wait_for_selector(".palm-panel table tbody tr")

                def table_state():
                    return page.evaluate(
                        """() => {
                          const panel = document.querySelector('.palm-panel');
                          const hdr = panel.querySelector('.panel-hdr');
                          const table = panel.querySelector('table');
                          const heads = [...table.querySelectorAll('thead th')].map(th => Math.round(th.getBoundingClientRect().height));
                          const rows = [...table.querySelectorAll('tbody tr')].map(tr => {
                            const cells = [...tr.querySelectorAll('td')];
                            const dash = td => {
                              const na = td.querySelector('.na');
                              return na ? {dash:true, title: na.getAttribute('title') || td.getAttribute('title')} : {dash:false, text: td.textContent.trim(), cls: td.className, title: td.getAttribute('title')};
                            };
                            return {
                              month: cells[0].textContent.trim(),
                              value: dash(cells[1]),
                              ly: dash(cells[2]),
                              ytd: dash(cells[3]),
                              lyYtd: dash(cells[4]),
                              yoy: dash(cells[5])
                            };
                          });
                          return {
                            hdr: Math.round(hdr.getBoundingClientRect().height),
                            heads,
                            scroll: document.documentElement.scrollWidth <= 1280,
                            tableScroll: table.scrollWidth <= table.clientWidth + 1,
                            rows
                          };
                        }"""
                    )

                header_h = None
                for metric, stocks in (
                    ("Production", False),
                    ("Exports", False),
                    ("Imports", False),
                    ("Closing stocks", True),
                ):
                    page.locator("#palm-metric").get_by_role("button", name=metric, exact=True).click()
                    page.wait_for_selector(".palm-panel table tbody tr")
                    state = table_state()
                    assert state["scroll"] is True
                    assert state["tableScroll"] is True
                    assert state["hdr"] == 40
                    assert max(state["heads"]) == min(state["heads"])
                    if header_h is None:
                        header_h = state["heads"][0]
                    else:
                        assert state["heads"][0] == header_h
                    assert len(state["rows"]) == 11
                    for row in state["rows"]:
                        assert row["value"]["dash"] is False
                        assert row["ly"]["dash"] is False
                        assert row["yoy"]["dash"] is False
                        assert row["yoy"]["text"].endswith("%")
                        if stocks:
                            assert row["ytd"]["dash"] is True and row["ytd"]["title"] == "Not available"
                            assert row["lyYtd"]["dash"] is True and row["lyYtd"]["title"] == "Not available"
                            assert "same month last year" in (row["yoy"]["title"] or "")
                        else:
                            assert row["ytd"]["dash"] is False
                            assert row["lyYtd"]["dash"] is False
                    latest = state["rows"][0]
                    assert latest["month"] == "Nov 2026"
                    if stocks:
                        palm = __import__("json").loads((root / "data" / "palm.json").read_text(encoding="utf-8"))
                        now = palm["series"]["stocks"]["2026-11"]
                        ago = palm["series"]["stocks"]["2025-11"]
                        pct = (now - ago) / ago * 100
                        signed = ("+" if pct >= 0 else "") + f"{pct:.1f}%"
                        assert latest["yoy"]["text"] == signed
                        assert latest["yoy"]["cls"] in ("cftc-up", "cftc-dn")
            finally:
                browser.close()
    finally:
        httpd.shutdown()


def test_crush_and_ethanol_tables_compare_with_last_year():
    """Year-ago columns follow the exports week-over-week colouring, and weeks match by marketing-year week."""
    import json
    import subprocess
    root = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        ["node", "-e", r"""
const api = require('./js/desk.js');
const data = JSON.parse(require('fs').readFileSync('data/processing.json','utf8'));
const crush = data.soy.rows.find(r => r.label === 'Soybeans crushed');
const factor = data.ethanol.implied_grind.gallons_per_bushel;
const weeks = data.ethanol.weeks.map(w => ({
  period: w.week,
  value: w.value==null ? null : w.value * 7 * 1000 * 42 / factor / 1e6
}));
const alcohol = data.corn_alcohol.rows[0];
const out = {
  crush: api.deskCompareRows(crush.months, 9, false)[0],
  weekly: api.deskCompareRows(weeks, 9, true)[0],
  monthly: api.deskCompareRows(alcohol.months, 9, false)[0],
  matched: api.deskWeekOn(2025, 9, api.deskWeekIndex(data.ethanol.weeks[data.ethanol.weeks.length-1].week, 9).index),
  hole: api.deskCompareRows([
    {period:'2026-09', value:10},
    {period:'2026-10', value:20},
    {period:'2025-09', value:8}
  ], 9, false)[0]
};
process.stdout.write(JSON.stringify(out));
"""],
        cwd=root, check=True, capture_output=True, text=True,
    )
    got = json.loads(proc.stdout)
    raw = json.loads((root / "data" / "processing.json").read_text(encoding="utf-8"))
    crush_months = {m["period"]: m["value"] for m in next(r for r in raw["soy"]["rows"] if r["label"] == "Soybeans crushed")["months"]}
    crush = got["crush"]
    assert crush["period"] == "2026-10"
    assert crush["value"] == crush_months["2026-10"]
    assert crush["ly"] == crush_months["2025-10"]
    assert abs(crush["ytd"] - (crush_months["2026-09"] + crush_months["2026-10"])) < 1e-9
    assert abs(crush["lyYtd"] - (crush_months["2025-09"] + crush_months["2025-10"])) < 1e-9
    assert abs(crush["yoy"] - (crush["ytd"] - crush["lyYtd"]) / crush["lyYtd"] * 100) < 1e-9
    assert crush["yoy"] < 0
    weekly = got["weekly"]
    latest = raw["ethanol"]["weeks"][-1]["week"]
    assert weekly["period"] == latest
    assert weekly["weekNo"] is not None
    factor = raw["ethanol"]["implied_grind"]["gallons_per_bushel"]
    if weekly["lyPeriod"]:
        ly_bpd = next(w["value"] for w in raw["ethanol"]["weeks"] if w["week"] == weekly["lyPeriod"])
        assert abs(weekly["ly"] - ly_bpd * 7 * 1000 * 42 / factor / 1e6) < 1e-6
        assert weekly["lyYtd"] is not None
    monthly = got["monthly"]
    assert monthly["period"] == "2026-10"
    assert monthly["ly"] is not None and monthly["yoy"] > 0
    assert got["hole"]["ly"] is None and got["hole"]["lyYtd"] is None and got["hole"]["yoy"] is None
    desk = (root / "js" / "desk.js").read_text(encoding="utf-8")
    assert "Year ago" in desk and "LY cumulative" in desk and ">YoY</th>" in desk
    assert "cftc-up" in desk and "cftc-dn" in desk
    assert "Not available" in desk


def test_meal_and_oil_stocks_keep_cumulative_blank_and_compute_monthly_yoy():
    """Stocks are a level, so cumulative columns stay blank. YoY uses the same published month last year."""
    import json
    import subprocess
    root = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        ["node", "-e", r"""
const api = require('./js/desk.js');
const data = JSON.parse(require('fs').readFileSync('data/processing.json','utf8'));
function months(label){
  return data.soy.rows.find(r => r.label === label).months;
}
const mealStocks = api.historyRows(months('Soybean meal stocks'), 9, false, 1, '', true);
const oilStocks = api.historyRows(months('Crude soybean oil stocks'), 9, false, 1, '', true);
const meal = api.historyRows(months('Soybean meal'), 9, false, 1, '', false);
process.stdout.write(JSON.stringify({
  mealStocksLatest: mealStocks[0],
  oilStocksLatest: oilStocks[0],
  mealLatest: meal[0],
  mealStocksBlankYtd: mealStocks.every(r => r.ytd==null && r.lyYtd==null),
  oilStocksBlankYtd: oilStocks.every(r => r.ytd==null && r.lyYtd==null),
  mealStocksHaveYoy: mealStocks.every(r => r.yoy!=null && r.ly!=null),
  oilStocksHaveYoy: oilStocks.every(r => r.yoy!=null && r.ly!=null)
}));
"""],
        cwd=root, check=True, capture_output=True, text=True,
    )
    got = json.loads(proc.stdout)
    raw = json.loads((root / "data" / "processing.json").read_text(encoding="utf-8"))

    def series(label):
        return {m["period"]: m["value"] for m in next(r for r in raw["soy"]["rows"] if r["label"] == label)["months"]}

    meal_stocks = series("Soybean meal stocks")
    oil_stocks = series("Crude soybean oil stocks")
    meal = series("Soybean meal")
    latest_meal = got["mealStocksLatest"]
    assert latest_meal["label"] == "Oct 2026"
    assert latest_meal["value"] == meal_stocks["2026-10"]
    assert latest_meal["ly"] == meal_stocks["2025-10"]
    assert latest_meal["ytd"] is None and latest_meal["lyYtd"] is None
    assert abs(latest_meal["yoy"] - (meal_stocks["2026-10"] - meal_stocks["2025-10"]) / meal_stocks["2025-10"] * 100) < 1e-9
    latest_oil = got["oilStocksLatest"]
    assert latest_oil["value"] == oil_stocks["2026-10"]
    assert latest_oil["ly"] == oil_stocks["2025-10"]
    assert latest_oil["ytd"] is None and latest_oil["lyYtd"] is None
    assert abs(latest_oil["yoy"] - (oil_stocks["2026-10"] - oil_stocks["2025-10"]) / oil_stocks["2025-10"] * 100) < 1e-9
    assert got["mealStocksBlankYtd"] is True and got["oilStocksBlankYtd"] is True
    assert got["mealStocksHaveYoy"] is True and got["oilStocksHaveYoy"] is True
    meal_latest = got["mealLatest"]
    ytd = meal["2026-09"] + meal["2026-10"]
    ly_ytd = meal["2025-09"] + meal["2025-10"]
    assert meal_latest["ytd"] == ytd
    assert meal_latest["lyYtd"] == ly_ytd
    assert abs(meal_latest["yoy"] - (ytd - ly_ytd) / ly_ytd * 100) < 1e-9
    desk = (root / "js" / "desk.js").read_text(encoding="utf-8")
    assert "Year-on-year is this month versus the same month last year." in desk
    assert "This month versus the same month last year, from the published levels." in desk


def test_demand_tabs_fit_at_1280_and_stocks_show_monthly_yoy():
    """Renamed Demand tabs stay on one header line, and meal/oil stocks rows print monthly YoY."""
    import json
    import threading
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    import pytest
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    root = Path(__file__).resolve().parents[1]
    handler = partial(SimpleHTTPRequestHandler, directory=str(root))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as playwright:
            import shutil
            chrome = shutil.which("google-chrome") or shutil.which("chromium")
            browser = playwright.chromium.launch(**({"executable_path": chrome, "headless": True} if chrome else {"headless": True}))
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.add_init_script("sessionStorage.setItem('pw-ok','1'); localStorage.clear();")
                page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/index.html?page=usda", wait_until="networkidle")

                def header_state():
                    return page.evaluate(
                        """() => {
                          const panel = document.querySelector('#comm-exports .demand-panel');
                          const hdr = panel.querySelector('.panel-hdr');
                          const items = [...panel.querySelectorAll('.demand-items .tbtn')].map(b => b.textContent.trim());
                          const ids = [...panel.querySelectorAll('.demand-items .tbtn')].map(b => b.dataset.item);
                          const buttons = [...panel.querySelectorAll('.panel-hdr .tbtn')];
                          const tops = buttons.map(b => Math.round(b.getBoundingClientRect().top));
                          const hdrBox = hdr.getBoundingClientRect();
                          const overflow = buttons.some(b => {
                            const box = b.getBoundingClientRect();
                            return box.right > hdrBox.right + 1 || box.left < hdrBox.left - 1;
                          });
                          return {
                            hdr: Math.round(hdrBox.height),
                            items,
                            ids,
                            wrap: tops.length ? Math.max(...tops) - Math.min(...tops) > 2 : false,
                            overflow,
                            scroll: document.documentElement.scrollWidth <= 1280,
                            panelScroll: panel.scrollWidth <= panel.clientWidth + 1
                          };
                        }"""
                    )

                def stocks_state():
                    return page.evaluate(
                        """() => {
                          const view = document.querySelector('#comm-exports .demand-view[data-mode="table"]:not(.is-off)');
                          const table = view && view.querySelector('table');
                          if(!table) return null;
                          const heads = [...table.querySelectorAll('thead th')].map(th => Math.round(th.getBoundingClientRect().height));
                          const rows = [...table.querySelectorAll('tbody tr')].map(tr => {
                            const cells = [...tr.querySelectorAll('td')];
                            const dash = td => !!td.querySelector('.na');
                            return {
                              month: cells[0].textContent.trim(),
                              ytdDash: dash(cells[3]),
                              lyYtdDash: dash(cells[4]),
                              yoyDash: dash(cells[5]),
                              yoy: cells[5].textContent.trim(),
                              yoyTitle: cells[5].getAttribute('title') || '',
                              yoyClass: cells[5].className
                            };
                          });
                          return {heads, rows, tableScroll: table.scrollWidth <= table.clientWidth + 1};
                        }"""
                    )

                expected = {
                    "Corn": (["Exports", "Ethanol (EIA)", "Ethanol (NASS)"], ["exports", "ethanol", "ethanol-nass"]),
                    "Meal": (["Exports", "Production", "Stocks"], ["exports", "meal", "meal-stocks"]),
                    "Vegoils": (["Exports", "Soyoil production", "Soyoil stocks"], ["exports", "oil", "oil-stocks"]),
                }
                raw = json.loads((root / "data" / "processing.json").read_text(encoding="utf-8"))
                for comm, (labels, ids) in expected.items():
                    page.locator("#comm-toggle").get_by_role("button", name=comm, exact=True).click()
                    page.wait_for_selector("#comm-exports .demand-items .tbtn")
                    page.wait_for_function(
                        """() => {
                          const view = document.querySelector('#comm-exports .demand-view:not(.is-off)');
                          return !!view && /\\d/.test((view.innerText || '').replace(/,/g, ''));
                        }""",
                        timeout=20000,
                    )
                    for label in labels:
                        page.locator("#comm-exports .demand-items").get_by_role("button", name=label, exact=True).click()
                        page.wait_for_timeout(50)
                        state = header_state()
                        assert state["items"] == labels, (comm, state)
                        assert state["ids"] == ids, (comm, state)
                        assert state["hdr"] == 40, (comm, label, state)
                        assert state["wrap"] is False, (comm, label, state)
                        assert state["overflow"] is False, (comm, label, state)
                        assert state["scroll"] is True, (comm, label, state)
                        assert state["panelScroll"] is True, (comm, label, state)
                    if comm in ("Meal", "Vegoils"):
                        stocks_label = "Stocks" if comm == "Meal" else "Soyoil stocks"
                        series_label = "Soybean meal stocks" if comm == "Meal" else "Crude soybean oil stocks"
                        page.locator("#comm-exports .demand-items").get_by_role("button", name=stocks_label, exact=True).click()
                        page.wait_for_selector('#comm-exports .demand-view[data-item$="-stocks"][data-mode="table"]:not(.is-off) tbody tr')
                        stocks = stocks_state()
                        assert stocks and stocks["tableScroll"] is True
                        assert max(stocks["heads"]) == min(stocks["heads"])
                        months = {m["period"]: m["value"] for m in next(r for r in raw["soy"]["rows"] if r["label"] == series_label)["months"]}
                        now = months["2026-10"]
                        ago = months["2025-10"]
                        pct = (now - ago) / ago * 100
                        signed = ("+" if pct >= 0 else "") + f"{pct:.1f}%"
                        latest = stocks["rows"][0]
                        assert latest["month"] == "Oct 2026"
                        assert latest["ytdDash"] is True and latest["lyYtdDash"] is True
                        assert latest["yoyDash"] is False
                        assert latest["yoy"] == signed
                        assert "same month last year" in latest["yoyTitle"]
                        assert latest["yoyClass"] in ("cftc-up", "cftc-dn")
                        for row in stocks["rows"]:
                            assert row["ytdDash"] is True and row["lyYtdDash"] is True
                            if not row["yoyDash"]:
                                assert row["yoy"].endswith("%")
            finally:
                browser.close()
    finally:
        httpd.shutdown()


def test_canola_demand_rows_use_published_cgc_fields():
    """Deliveries, domestic disappearance, exports, and stocks come from the CGC JSON, with no filled-in weeks."""
    import json
    import subprocess

    root = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        ["node", "-e", r"""
global.CGC = JSON.parse(require('fs').readFileSync('data/cgc.json','utf8'));
const api = require('./js/desk.js');
const deliveries = api.cgcDemandRows('del_wk', 'del_cy');
const domestic = api.cgcDemandRows('dom_wk', 'dom_cy');
const exports = api.cgcDemandRows('exp_wk', 'exp_cy');
const stocks = api.cgcDemandRows('stk', null, true);
process.stdout.write(JSON.stringify({
  deliveries: deliveries[0],
  domestic: domestic[0],
  exports: exports[0],
  stocks: stocks[0],
  stocksBlank: stocks.every(r => r.ytd==null && r.lyYtd==null),
  stocksHaveYoy: stocks.filter(r => r.value!=null && r.ly!=null).every(r => r.yoy!=null),
  n: deliveries.length
}));
"""],
        cwd=root, check=True, capture_output=True, text=True,
    )
    got = json.loads(proc.stdout)
    raw = json.loads((root / "data" / "cgc.json").read_text(encoding="utf-8"))
    cur = raw["current"]
    prev = str(int(cur[:4]) - 1) + "-" + str(int(cur[5:]) - 1)
    i = raw["latest_week"] - 1
    series = raw["grains"]["canola"][cur]
    prior = raw["grains"]["canola"][prev]
    assert got["n"] == raw["latest_week"]
    for key, week, cy in (
        ("deliveries", "del_wk", "del_cy"),
        ("domestic", "dom_wk", "dom_cy"),
        ("exports", "exp_wk", "exp_cy"),
    ):
        row = got[key]
        assert row["value"] == series[week][i]
        assert row["ly"] == prior[week][i]
        assert row["ytd"] == series[cy][i]
        assert row["lyYtd"] == prior[cy][i]
        assert abs(row["yoy"] - (series[cy][i] - prior[cy][i]) / prior[cy][i] * 100) < 1e-9
    stocks = got["stocks"]
    assert stocks["value"] == series["stk"][i]
    assert stocks["ly"] == prior["stk"][i]
    assert stocks["ytd"] is None and stocks["lyYtd"] is None
    assert abs(stocks["yoy"] - (series["stk"][i] - prior["stk"][i]) / prior["stk"][i] * 100) < 1e-9
    assert got["stocksBlank"] is True
    assert got["stocksHaveYoy"] is True
    desk = (root / "js" / "desk.js").read_text(encoding="utf-8")
    assert "crush_wk" not in desk
    assert "cgcDemandRows('dom_wk', 'dom_cy')" in desk
    assert "This week versus the same week last year, from the published levels." in desk


def test_canola_demand_tabs_fit_at_1280_and_stocks_show_weekly_yoy():
    """Canola Demand stays on one header line, and stocks keep cumulative columns blank with weekly YoY."""
    import json
    import threading
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    root = Path(__file__).resolve().parents[1]
    handler = partial(SimpleHTTPRequestHandler, directory=str(root))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as playwright:
            import shutil
            chrome = shutil.which("google-chrome") or shutil.which("chromium")
            browser = playwright.chromium.launch(**({"executable_path": chrome, "headless": True} if chrome else {"headless": True}))
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.add_init_script("sessionStorage.setItem('pw-ok','1'); localStorage.clear();")
                page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/index.html?page=usda", wait_until="networkidle")
                page.locator("#comm-toggle").get_by_role("button", name="Canola", exact=True).click()
                page.wait_for_selector("#comm-exports .demand-items .tbtn")
                page.wait_for_function(
                    """() => {
                      const view = document.querySelector('#comm-exports .demand-view[data-item="deliveries"]:not(.is-off)');
                      return !!view && /\\d/.test((view.innerText || '').replace(/,/g, ''));
                    }""",
                    timeout=20000,
                )

                def header_state():
                    return page.evaluate(
                        """() => {
                          const panel = document.querySelector('#comm-exports .demand-panel');
                          const hdr = panel.querySelector('.panel-hdr');
                          const items = [...panel.querySelectorAll('.demand-items .tbtn')].map(b => b.textContent.trim());
                          const ids = [...panel.querySelectorAll('.demand-items .tbtn')].map(b => b.dataset.item);
                          const buttons = [...panel.querySelectorAll('.panel-hdr .tbtn')];
                          const tops = buttons.map(b => Math.round(b.getBoundingClientRect().top));
                          const hdrBox = hdr.getBoundingClientRect();
                          const overflow = buttons.some(b => {
                            const box = b.getBoundingClientRect();
                            return box.right > hdrBox.right + 1 || box.left < hdrBox.left - 1;
                          });
                          const view = panel.querySelector('.demand-view:not(.is-off)');
                          const table = view && view.querySelector('table');
                          const heads = table ? [...table.querySelectorAll('thead th')].map(th => Math.round(th.getBoundingClientRect().height)) : [];
                          const headText = table ? [...table.querySelectorAll('thead th')].map(th => th.textContent.replace(/\\s+/g, ' ').trim()) : [];
                          return {
                            hdr: Math.round(hdrBox.height),
                            items,
                            ids,
                            wrap: tops.length ? Math.max(...tops) - Math.min(...tops) > 2 : false,
                            overflow,
                            scroll: document.documentElement.scrollWidth <= 1280,
                            panelScroll: panel.scrollWidth <= panel.clientWidth + 1,
                            tableScroll: table ? table.scrollWidth <= table.clientWidth + 1 : false,
                            heads,
                            headText,
                            charts: panel.querySelectorAll('.flow-chart, [data-flow]').length,
                            modeButtons: [...panel.querySelectorAll('button')].map(b => b.textContent.trim()).filter(t => t==='Chart' || t==='Table')
                          };
                        }"""
                    )

                def table_state():
                    return page.evaluate(
                        """() => {
                          const view = document.querySelector('#comm-exports .demand-view[data-mode="table"]:not(.is-off)');
                          const table = view && view.querySelector('table');
                          if(!table) return null;
                          const rows = [...table.querySelectorAll('tbody tr')].map(tr => {
                            const cells = [...tr.querySelectorAll('td')];
                            const dash = td => !!td.querySelector('.na');
                            return {
                              week: cells[0].textContent.trim(),
                              value: cells[1].textContent.trim(),
                              ly: cells[2].textContent.trim(),
                              ytdDash: dash(cells[3]),
                              lyYtdDash: dash(cells[4]),
                              ytd: cells[3].textContent.trim(),
                              lyYtd: cells[4].textContent.trim(),
                              yoyDash: dash(cells[5]),
                              yoy: cells[5].textContent.trim(),
                              yoyTitle: cells[5].getAttribute('title') || '',
                              yoyClass: cells[5].className,
                              valueClass: cells[1].className
                            };
                          });
                          return {rows};
                        }"""
                    )

                labels = ["Deliveries", "Domestic", "Canada exports", "Stocks", "Australia exports"]
                ids = ["deliveries", "domestic", "canada", "stocks", "australia"]
                raw = json.loads((root / "data" / "cgc.json").read_text(encoding="utf-8"))
                series = raw["grains"]["canola"][raw["current"]]
                prior = raw["grains"]["canola"]["2025-2026"]
                i = raw["latest_week"] - 1
                expected_week = {
                    "Deliveries": f"{series['del_wk'][i]:,.1f}",
                    "Domestic": f"{series['dom_wk'][i]:,.1f}",
                    "Canada exports": f"{series['exp_wk'][i]:,.1f}",
                    "Stocks": f"{series['stk'][i]:,.1f}",
                }
                for label in labels:
                    page.locator("#comm-exports .demand-items").get_by_role("button", name=label, exact=True).click()
                    page.wait_for_timeout(50)
                    page.wait_for_function(
                        """() => {
                          const view = document.querySelector('#comm-exports .demand-view:not(.is-off)');
                          return !!view && /\\d/.test((view.innerText || '').replace(/,/g, ''));
                        }""",
                        timeout=20000,
                    )
                    state = header_state()
                    assert state["items"] == labels, state
                    assert state["ids"] == ids, state
                    assert state["hdr"] == 40, (label, state)
                    assert state["wrap"] is False, (label, state)
                    assert state["overflow"] is False, (label, state)
                    assert state["scroll"] is True, (label, state)
                    assert state["panelScroll"] is True, (label, state)
                    assert state["tableScroll"] is True, (label, state)
                    assert state["charts"] == 0, (label, state)
                    assert state["modeButtons"] == [], (label, state)
                    if label != "Australia exports":
                        assert state["headText"] == ["Week ending", "000 t", "Year ago", "MY cumulative", "LY cumulative", "YoY"], (label, state)
                        assert max(state["heads"]) == min(state["heads"]), (label, state)
                        table = table_state()
                        latest = table["rows"][0]
                        assert latest["value"] == expected_week[label]
                        if label == "Stocks":
                            pct = (series["stk"][i] - prior["stk"][i]) / prior["stk"][i] * 100
                            signed = ("+" if pct >= 0 else "") + f"{pct:.1f}%"
                            assert latest["ytdDash"] is True and latest["lyYtdDash"] is True
                            assert latest["yoyDash"] is False
                            assert latest["yoy"] == signed
                            assert "same week last year" in latest["yoyTitle"]
                            assert latest["yoyClass"] in ("cftc-up", "cftc-dn")
                            for row in table["rows"]:
                                assert row["ytdDash"] is True and row["lyYtdDash"] is True
                                if not row["yoyDash"]:
                                    assert row["yoy"].endswith("%")
                        else:
                            cy = {"Deliveries": "del_cy", "Domestic": "dom_cy", "Canada exports": "exp_cy"}[label]
                            ly_cy = {"Deliveries": "del_cy", "Domestic": "dom_cy", "Canada exports": "exp_cy"}[label]
                            pct = (series[cy][i] - prior[ly_cy][i]) / prior[ly_cy][i] * 100
                            signed = ("+" if pct >= 0 else "") + f"{pct:.1f}%"
                            assert latest["ytdDash"] is False and latest["lyYtdDash"] is False
                            assert latest["yoy"] == signed
            finally:
                browser.close()
    finally:
        httpd.shutdown()


def test_demand_and_mpob_toggles_sit_beside_the_panel_title():
    """Demand and MPOB view toggles sit flush-left beside the title. As-of stays on the far right."""
    import threading
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    root = Path(__file__).resolve().parents[1]
    handler = partial(SimpleHTTPRequestHandler, directory=str(root))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as playwright:
            import shutil
            chrome = shutil.which("google-chrome") or shutil.which("chromium")
            browser = playwright.chromium.launch(**({"executable_path": chrome, "headless": True} if chrome else {"headless": True}))
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.add_init_script("sessionStorage.setItem('pw-ok','1'); localStorage.clear();")
                page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/index.html?page=usda", wait_until="networkidle")

                def header_place(panel_sel, toggle_sel):
                    return page.evaluate(
                        """([panelSel, toggleSel]) => {
                          const panel = document.querySelector(panelSel);
                          const hdr = panel.querySelector('.panel-hdr');
                          const title = hdr.querySelector('.panel-title');
                          const toggle = hdr.querySelector(toggleSel);
                          const asof = hdr.querySelector('.asof');
                          const info = hdr.querySelector('.prov-i');
                          const hdrBox = hdr.getBoundingClientRect();
                          const titleBox = title.getBoundingClientRect();
                          const toggleBox = toggle.getBoundingClientRect();
                          const asofBox = asof ? asof.getBoundingClientRect() : null;
                          const infoBox = info ? info.getBoundingClientRect() : null;
                          const end = hdr.querySelector('.hdr-end');
                          const buttons = [...hdr.querySelectorAll('.tbtn')];
                          const tops = buttons.map(b => Math.round(b.getBoundingClientRect().top));
                          return {
                            hdr: Math.round(hdrBox.height),
                            titleRight: Math.round(titleBox.right),
                            toggleLeft: Math.round(toggleBox.left),
                            toggleRight: Math.round(toggleBox.right),
                            asofLeft: asofBox ? Math.round(asofBox.left) : null,
                            asofRight: asofBox ? Math.round(asofBox.right) : null,
                            infoRight: infoBox ? Math.round(infoBox.right) : null,
                            hdrLeft: Math.round(hdrBox.left),
                            hdrRight: Math.round(hdrBox.right),
                            gap: Math.round(toggleBox.left - titleBox.right),
                            asofGap: asofBox ? Math.round(asofBox.left - toggleBox.right) : null,
                            toggleInEnd: !!(end && end.contains(toggle)),
                            wrap: tops.length ? Math.max(...tops) - Math.min(...tops) > 2 : false,
                            overflow: buttons.some(b => {
                              const box = b.getBoundingClientRect();
                              return box.right > hdrBox.right + 1 || box.left < hdrBox.left - 1;
                            }),
                            scroll: document.documentElement.scrollWidth <= 1280,
                            panelScroll: panel.scrollWidth <= panel.clientWidth + 1,
                            dark: document.body.classList.contains('dark'),
                            light: document.body.classList.contains('light')
                          };
                        }""",
                        [panel_sel, toggle_sel],
                    )

                def assert_left_toggle(state, label):
                    assert state["hdr"] == 40, (label, state)
                    assert state["toggleInEnd"] is False, (label, state)
                    assert 4 <= state["gap"] <= 16, (label, state)
                    assert state["asofLeft"] is not None, (label, state)
                    assert state["asofGap"] is not None and state["asofGap"] >= 24, (label, state)
                    assert state["asofLeft"] > (state["hdrLeft"] + state["hdrRight"]) / 2, (label, state)
                    assert state["infoRight"] is not None and state["hdrRight"] - state["infoRight"] <= 20, (label, state)
                    assert state["wrap"] is False, (label, state)
                    assert state["overflow"] is False, (label, state)
                    assert state["scroll"] is True, (label, state)
                    assert state["panelScroll"] is True, (label, state)

                for theme in ("dark", "light"):
                    page.evaluate(
                        """theme => {
                          document.body.classList.toggle('dark', theme==='dark');
                          document.body.classList.toggle('light', theme==='light');
                        }""",
                        theme,
                    )
                    for comm, toggle_sel in (
                        ("Canola", ".demand-items"),
                        ("Corn", ".demand-items"),
                        ("Meal", ".demand-items"),
                        ("Vegoils", ".demand-items"),
                    ):
                        page.locator("#comm-toggle").get_by_role("button", name=comm, exact=True).click()
                        page.wait_for_selector("#comm-exports .demand-panel .panel-hdr .demand-items")
                        page.wait_for_function(
                            """() => {
                              const view = document.querySelector('#comm-exports .demand-view:not(.is-off)');
                              return !!view && /\\d/.test((view.innerText || '').replace(/,/g, ''));
                            }""",
                            timeout=20000,
                        )
                        assert_left_toggle(header_place("#comm-exports .demand-panel", toggle_sel), (theme, comm))

                    page.locator("#comm-toggle").get_by_role("button", name="Vegoils", exact=True).click()
                    page.wait_for_selector(".palm-panel #palm-metric")
                    page.wait_for_selector(".palm-panel table tbody tr")
                    assert_left_toggle(header_place(".palm-panel", "#palm-metric"), (theme, "MPOB"))
            finally:
                browser.close()
    finally:
        httpd.shutdown()



