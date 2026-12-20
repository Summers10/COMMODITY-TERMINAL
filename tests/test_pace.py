"""Hand-checked pace maths. The browser uses the same rules in js/pace.js."""
import json
import subprocess
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from scripts.pace import (
    build_series_pace,
    canola_domestic,
    cgc_pace_row,
    pace_balance,
    pace_domestic,
    pace_yield_production,
    cgc_shares,
    esr_week,
    fas_shares,
    pace_ending,
    pace_metrics,
    domestic_for_ending,
    nass_use_pace,
    processing_lookup,
    trailing_weekly,
    yield_lookup,
)

ROOT = Path(__file__).resolve().parents[1]

# Week 17 of 2026-27, read off the CGC file and the 19 Nov 2026 AAFC outlook.
# Finals are the last printed crop-year total of each complete year.
EXPORT_SHARES = [
    Decimal("2087.5") / Decimal("9142.9"),
    Decimal("3888.3") / Decimal("9518.6"),
    Decimal("2026.7") / Decimal("6859.3"),
    Decimal("2643.7") / Decimal("8101.1"),
    Decimal("2379.3") / Decimal("5113.3"),
]
CRUSH_SHARES = [
    Decimal("3938.1") / Decimal("12719.6"),
    Decimal("3895.4") / Decimal("11523.8"),
    Decimal("3475.1") / Decimal("11252.1"),
    Decimal("3167.1") / Decimal("10285.0"),
    Decimal("3187.1") / Decimal("9339.4"),
]


def half_up(value, places):
    quant = Decimal("1").scaleb(-places)
    return Decimal(value).quantize(quant, rounding=ROUND_HALF_UP)


def test_canola_export_pace_matches_the_hand_fixture():
    """3,106.5 kt exported by week 17 against the AAFC 7,700 kt forecast."""
    weekly = [Decimal("308.5"), Decimal("141.0"), Decimal("202.1"), Decimal("167.9")]
    metrics = pace_metrics(3106.5, 7700, 17, 52, [float(v) for v in weekly], [float(v) for v in EXPORT_SHARES])
    avg = sum(EXPORT_SHARES) / 5
    projection = Decimal("3106.5") / avg
    assert metrics["ytd"] == 3106.5
    assert metrics["forecast"] == 7700
    assert metrics["weeks_left"] == 35
    assert metrics["early"] is False
    assert abs(metrics["pct"] - float(Decimal("3106.5") / Decimal("7700") * 100)) < 1e-9
    assert abs(metrics["share_avg"] - float(avg)) < 1e-12
    assert abs(metrics["projection"] - float(projection)) < 1e-6
    assert abs(metrics["needed"] - float((Decimal("7700") - Decimal("3106.5")) / 35)) < 1e-9
    assert abs(metrics["avg4"] - float(sum(weekly) / 4)) < 1e-9
    assert half_up(Decimal("3106.5") / Decimal("7700") * 100, 1) == Decimal("40.3")
    assert half_up(avg * 100, 1) == Decimal("34.5")
    assert half_up(projection, 1) == Decimal("9009.9")
    assert half_up(projection - Decimal("7700"), 1) == Decimal("1309.9")
    assert half_up((projection - Decimal("7700")) / Decimal("7700") * 100, 1) == Decimal("17.0")
    assert half_up((Decimal("7700") - Decimal("3106.5")) / 35, 1) == Decimal("131.2")
    assert half_up(sum(weekly) / 4, 1) == Decimal("204.9")


def test_canola_crush_pace_uses_domestic_disappearance():
    weekly = [Decimal("190.8"), Decimal("246.3"), Decimal("272.9"), Decimal("281.8")]
    metrics = pace_metrics(4288.7, 14000, 17, 52, [float(v) for v in weekly], [float(v) for v in CRUSH_SHARES])
    avg = sum(CRUSH_SHARES) / 5
    projection = Decimal("4288.7") / avg
    assert abs(metrics["projection"] - float(projection)) < 1e-6
    assert half_up(Decimal("4288.7") / Decimal("14000") * 100, 1) == Decimal("30.6")
    assert half_up(avg * 100, 1) == Decimal("32.1")
    assert metrics["projection_reason"] is None


def test_early_weeks_blank_the_projection_only():
    metrics = pace_metrics(100, 400, 8, 52, [1, 2, 3, 4], [0.2, 0.2, 0.2, 0.2, 0.2])
    assert metrics["early"] is True
    assert metrics["projection"] is None
    assert metrics["vs"] is None
    assert metrics["vs_pct"] is None
    assert metrics["projection_reason"] == "early"
    assert metrics["pct"] == 25
    assert abs(metrics["share_pct"] - 20) < 1e-9
    assert metrics["needed"] == (400 - 100) / (52 - 8)
    later = pace_metrics(100, 400, 9, 52, [1, 2, 3, 4], [0.2, 0.2, 0.2, 0.2, 0.2])
    assert later["projection"] == 500
    assert later["vs"] == 100
    assert later["vs_pct"] == 25


def test_five_shares_and_four_weeks_are_required():
    assert pace_metrics(10, 40, 20, 52, [1, 2, 3, 4], [0.2, 0.2, 0.2, 0.2])["share_avg"] is None
    assert pace_metrics(10, 40, 20, 52, [1, 2, 3, 4], [0.2, 0.2, 0.2, 0.2, None])["share_avg"] is None
    assert pace_metrics(10, 40, 20, 52, [1, None, 3, 4], [0.2] * 5)["avg4"] is None
    assert trailing_weekly([
        {"iso": "2026-11-12", "value": 1},
        {"iso": "2026-11-19", "value": 2},
        {"iso": "2026-12-03", "value": 4},
        {"iso": "2026-12-10", "value": 5},
    ]) is None


def test_ending_stocks_need_every_input():
    full = pace_ending({"bs": 100, "pr": 50, "im": 10, "dc": 40, "ex": 30})
    assert full["supply"] == 160
    assert full["use"] == 70
    assert full["end"] == 90
    assert abs(full["stu"] - (90 / 70 * 100)) < 1e-9
    assert pace_ending({"bs": 100, "pr": None, "im": 10, "dc": 40, "ex": 30}) is None
    assert pace_ending({"bs": 100, "im": 10, "dc": 40, "ex": 30}) is None
    assert canola_domestic(14501, 14000, 10000) == 10501
    assert canola_domestic(14501, None, 10000) is None


def test_esr_week_numbers_for_the_3_december_2026_report():
    assert esr_week("2026-12-03", "Jun 2026/May 2027") == 27
    assert esr_week("2026-12-03", "Sep 2026/Aug 2027") == 14
    assert esr_week("2026-12-03", "Oct 2026/Sep 2027") == 10
    assert esr_week("2026-12-03", "Aug 2026/Jul 2027") == 18
    assert esr_week("12/03/2026", "Sep 2026/Aug 2027") == 14


def test_five_year_shares_use_the_five_newest_complete_years():
    weeks = {}
    for i, year in enumerate(range(2017, 2023)):
        label = f"Sep {year}/Aug {year + 1}"
        weeks[f"{year}-11-01"] = {"mkt_year": label, "mkt_year_week": 10, "accumulated_exports": (i + 1) * 10}
        weeks[f"{year}-08-01"] = {"mkt_year": label, "mkt_year_week": 52, "accumulated_exports": 100}
    shares = fas_shares(weeks, "accumulated_exports", 10, "Sep 2026/Aug 2027")
    # 2017 is the sixth and oldest complete year, so it drops out.
    assert shares == [0.6, 0.5, 0.4, 0.3, 0.2]
    del weeks["2020-11-01"]
    assert fas_shares(weeks, "accumulated_exports", 10, "Sep 2026/Aug 2027") is None


def test_cgc_file_matches_the_week_17_export_example():
    """Week 17 stays in the file after a later week is published."""
    cgc = json.loads((ROOT / "data" / "cgc.json").read_text())
    sd = json.loads((ROOT / "data" / "sd.json").read_text())
    canola = sd["crops"]["canola"]
    forecast = canola["years"][canola["forecast_year"]]
    series = cgc["grains"]["canola"][cgc["current"]]
    assert series["exp_cy"][16] == 3106.5
    assert series["dom_cy"][16] == 4288.7
    assert forecast["exp"] == 7700
    assert forecast["fi"] == 14000
    assert sd["aafc"]["date"] == "2026-11-19"
    assert "exp" not in forecast["derived"]
    assert "fi" not in forecast["derived"]
    shares = cgc_shares(cgc, "exp_cy", 17)
    assert abs(shares[0] - float(EXPORT_SHARES[0])) < 1e-12
    weekly = [series["exp_wk"][i] for i in range(13, 17)]
    row = pace_metrics(3106.5, forecast["exp"], 17, 52, weekly, shares)
    assert abs(row["projection"] - float(Decimal("3106.5") / (sum(EXPORT_SHARES) / 5))) < 1e-6


def test_us_corn_shipments_against_wasde():
    """Week 14 corn stays a historical check. The live week is an identity, not a frozen total."""
    exports = json.loads((ROOT / "data" / "export_sales.json").read_text())
    history = json.loads((ROOT / "data" / "export_sales_history.json").read_text())
    psd = json.loads((ROOT / "data" / "psd_data.json").read_text())
    total = exports["commodities"]["CORN - UNMILLED"]["total"]
    week14 = dict(history["weeks"]["2026-12-03"]["CORN - UNMILLED"])
    week14.setdefault("mkt_year_week", 14)
    week14.setdefault("period_ending", "12/03/2026")
    assert week14["accumulated_exports"] == 16363222
    weekly = []
    for iso in ("2026-11-12", "2026-11-19", "2026-11-26", "2026-12-03"):
        weekly.append(history["weeks"][iso]["CORN - UNMILLED"]["weekly_exports"])
    assert weekly == [942597, 1193360, 973072, 1258824]
    from scripts.wasde_lock import same_edition
    wheat = json.loads((ROOT / "data" / "wheat_class.json").read_text())
    lock = json.loads((ROOT / "tests" / "wasde_edition_lock.json").read_text())
    # 83,190 is the November WASDE export forecast used by this worked example.
    # It is checked against the live file only while the lock is still that edition.
    if (
        same_edition(psd["_meta"], wheat, lock)
        and lock["wasde_number"] == "677"
        and lock["report_month"] == "November 2026"
    ):
        assert psd["Corn"]["United States"]["2026"]["ex"] == 83190
    forecast = psd["Corn"]["United States"]["2026"]["ex"] * 1000
    weeks = {iso: bag["CORN - UNMILLED"] for iso, bag in history["weeks"].items() if "CORN - UNMILLED" in bag}
    week14_pace = build_series_pace(weeks, week14, 83190 * 1000)
    ship14 = week14_pace["shipments"]
    assert ship14["week"] == 14
    assert ship14["ytd"] == 16363222
    latest4 = []
    for iso in sorted(history["weeks"]):
        rec = history["weeks"][iso].get("CORN - UNMILLED")
        if rec and rec.get("weekly_exports") is not None and rec.get("mkt_year") == "Sep 2026/Aug 2027":
            latest4.append(rec["weekly_exports"])
    latest4 = latest4[-4:]
    assert len(latest4) == 4
    assert ship14["avg4"] == sum(latest4) / 4
    built = build_series_pace(weeks, total, forecast)
    ship = built["shipments"]
    assert total["accumulated_exports"] > 0
    assert ship["ytd"] == total["accumulated_exports"]
    assert abs(ship["pct"] - (total["accumulated_exports"] / forecast * 100)) < 1e-9
    assert ship["projection"] is not None
    comm = built["commitments"]
    assert abs(comm["ytd"] - total["total_commitment"]) < 1e-6
    assert abs(comm["pct"] - (total["total_commitment"] / forecast * 100)) < 1e-6
    assert comm["projection"] is not None


def test_yield_and_processing_files_only_fill_rows_they_name():
    model = {"rows": [{
        "commodity": "Wheat", "country": "United States", "year": "2026",
        "yield_bu_ac": 51.2, "production_1000mt": 50000, "source": "Yield model", "as_of": "2026-12-01",
    }]}
    got = yield_lookup(model, "Wheat", "United States", "2026")
    assert got["yield_bu_ac"] == 51.2
    assert got["production_1000mt"] == 50000
    assert yield_lookup(model, "Corn", "United States", "2026") is None
    canola = {"Canola": {"Canada": {"2026": {"yield_bu_ac": 40}}}}
    assert yield_lookup(canola, "Canola", "Canada", "2026-2027")["yield_bu_ac"] == 40
    crush_only = {"Soybeans": {"United States": {"crush_1000mt": 62000, "source": "NASS"}}}
    assert processing_lookup(crush_only, "Soybeans", "United States", "2026") is None
    domestic = {"rows": [{
        "commodity": "Soybeans", "country": "United States", "year": "2026",
        "measure": "domestic", "value_1000mt": 64000, "source": "NASS",
    }]}
    assert processing_lookup(domestic, "Soybeans", "United States", "2026")["value_1000mt"] == 64000
    explicit = {"Corn": {"United States": {"ethanol_1000mt": 130000, "applies_to": "dc", "value_1000mt": 130000}}}
    assert processing_lookup(explicit, "Corn", "United States", "2026")["value_1000mt"] == 130000
    assert domestic_for_ending(78760, {"replaces_domestic": True, "value_1000mt": 64000}) == 64000
    assert domestic_for_ending(78760, {"replaces_domestic": False, "value_1000mt": 72067}) == 78760


def test_nass_crush_and_ethanol_show_on_domestic_use_without_entering_stocks():
    """December 2026 NASS file. Implied crush and fuel alcohol, converted at the sheet's bushel factors."""
    model = json.loads((ROOT / "data" / "processing.json").read_text())
    soy = nass_use_pace(model, "Soybeans")
    corn = nass_use_pace(model, "Corn")
    assert soy["million_bu"] == model["soy"]["rows"][0]["pace"]["implied"]
    assert corn["million_bu"] == model["corn_alcohol"]["rows"][0]["pace"]["implied"]
    assert soy["value_1000mt"] == soy["million_bu"] * 1000 / 36.7437
    assert corn["value_1000mt"] == corn["million_bu"] * 1000 / 39.368
    assert round(soy["value_1000mt"]) == 72067
    assert round(corn["value_1000mt"]) == 143694
    assert soy["replaces_domestic"] is False
    assert corn["replaces_domestic"] is False
    assert "not all of domestic use" in soy["note"]
    assert "The average uses" not in corn["note"]
    assert abs(soy["forecast_1000mt"] - model["soy"]["rows"][0]["pace"]["forecast"] * 1000 / 36.7437) < 1e-6
    soy_dc = pace_domestic(78760, soy["forecast_1000mt"], soy["value_1000mt"])
    assert soy_dc == 78760 - soy["forecast_1000mt"] + soy["value_1000mt"]
    assert abs(soy_dc - 78760) > 1000
    assert abs(soy_dc - soy["value_1000mt"]) > 1000
    corn_dc = pace_domestic(329710, corn["forecast_1000mt"], corn["value_1000mt"])
    assert corn_dc == 329710 - corn["forecast_1000mt"] + corn["value_1000mt"]
    assert pace_domestic(78760, soy["forecast_1000mt"], None) == 78760
    assert nass_use_pace(model, "Wheat") is None
    assert processing_lookup(model, "Soybeans", "United States", "2026") is None
    script = r"""
const api = require('./js/pace.js');
const fs = require('fs');
const model = JSON.parse(fs.readFileSync('data/processing.json','utf8'));
const out = {
  soy: api.nassUsePace(model, 'Soybeans'),
  corn: api.nassUsePace(model, 'Corn'),
  wheat: api.nassUsePace(model, 'Wheat'),
  stocks: api.domesticForEnding(78760, {replaces_domestic:false, value_1000mt:72067}),
  domestic: api.paceDomestic(78760, 75115.4, 72067.5),
  balance: api.paceBalance(8580, 124480, 680, 75712, 49749)
};
process.stdout.write(JSON.stringify(out));
"""
    proc = subprocess.run(["node", "-e", script], cwd=ROOT, check=True, capture_output=True, text=True)
    got = json.loads(proc.stdout)
    assert abs(got["soy"]["value_1000mt"] - soy["value_1000mt"]) < 1e-6
    assert abs(got["corn"]["value_1000mt"] - corn["value_1000mt"]) < 1e-6
    assert got["soy"]["note"] == soy["note"]
    assert got["wheat"] is None
    assert got["stocks"] == 78760
    assert abs(got["domestic"] - pace_domestic(78760, 75115.4, 72067.5)) < 1e-6
    py_bal = pace_balance(8580, 124480, 680, 75712, 49749)
    assert abs(got["balance"]["end"] - py_bal["end"]) < 1e-6
    assert abs(got["balance"]["stu"] - py_bal["stu"]) < 1e-6


def test_pace_sheet_keeps_published_lines_and_swaps_only_the_component():
    """Ending stocks are published supply minus the pace total use."""
    psd = json.loads((ROOT / "data" / "psd_data.json").read_text())
    proc = json.loads((ROOT / "data" / "processing.json").read_text())
    sales = json.loads((ROOT / "data" / "export_sales.json").read_text())
    history = json.loads((ROOT / "data" / "export_sales_history.json").read_text())
    soy_nass = nass_use_pace(proc, "Soybeans")
    corn_nass = nass_use_pace(proc, "Corn")

    def sheet(comm, series, nass):
        rec = psd[comm]["United States"]["2026"]
        weeks = {iso: bag[series] for iso, bag in history["weeks"].items() if series in bag}
        proj = build_series_pace(weeks, sales["commodities"][series]["total"], rec["ex"] * 1000)["shipments"]["projection"] / 1000
        dc = pace_domestic(rec["dc"], nass["forecast_1000mt"], nass["value_1000mt"]) if nass else rec["dc"]
        bal = pace_balance(rec["bs"], rec["pr"], rec["im"], dc, proj)
        return rec, proj, dc, bal

    soy_rec, soy_ex, soy_dc, soy = sheet("Soybeans", "SOYBEANS", soy_nass)
    corn_rec, corn_ex, corn_dc, corn = sheet("Corn", "CORN - UNMILLED", corn_nass)
    wheat_rec, wheat_ex, wheat_dc, wheat = sheet("Wheat", "ALL WHEAT", None)
    assert soy_dc != soy_nass["value_1000mt"]
    assert wheat_dc == wheat_rec["dc"]
    assert abs(soy["end"] - (soy_rec["bs"] + soy_rec["pr"] + soy_rec["im"] - soy_dc - soy_ex)) < 1e-6
    assert abs(corn["end"] - (corn_rec["bs"] + corn_rec["pr"] + corn_rec["im"] - corn_dc - corn_ex)) < 1e-6
    assert abs(wheat["end"] - (wheat_rec["bs"] + wheat_rec["pr"] + wheat_rec["im"] - wheat_dc - wheat_ex)) < 1e-6
    assert soy_dc != soy_rec["dc"]
    assert corn_dc != corn_rec["dc"]
    assert abs((soy["end"] - (soy_rec["bs"] + soy_rec["pr"] + soy_rec["im"] - soy_rec["dc"] - soy_rec["ex"])) - (-(soy_dc - soy_rec["dc"]) - (soy_ex - soy_rec["ex"]))) < 1e-6

    cgc = json.loads((ROOT / "data" / "cgc.json").read_text())
    sd = json.loads((ROOT / "data" / "sd.json").read_text())
    rec = sd["crops"]["canola"]["years"]["2026-2027"]
    exp = cgc_pace_row(cgc, "exp_cy", "exp_wk", rec["exp"])["projection"]
    crush = cgc_pace_row(cgc, "dom_cy", "dom_wk", rec["fi"])["projection"]
    dom = pace_domestic(rec["dom"], rec["fi"], crush)
    bal = pace_balance(rec["aafc_carry_in"], rec["prod"], rec["imp"], dom, exp, rec["supply"])
    assert abs(dom - (rec["dom"] - rec["fi"] + crush)) < 1e-9
    assert abs(bal["end"] - (rec["supply"] - dom - exp)) < 1e-6
    assert bal["end"] != rec["end"]
    assert bal["stu"] != rec["su"]


def test_model_yield_times_published_area_and_is_absent_without_the_file():
    """Production is harvested area times the model yield. The file's own production is ignored."""
    area, factor = 85900, 36.7437
    fixture = {"rows": [{
        "commodity": "Soybeans", "country": "United States", "year": "2026",
        "yield_bu_ac": 50, "production_1000mt": 1,
    }]}
    assert pace_yield_production(None, "Soybeans", "United States", "2026", area, factor) is None
    assert pace_yield_production({}, "Soybeans", "United States", "2026", area, factor) is None
    got = pace_yield_production(fixture, "Soybeans", "United States", "2026", area, factor)
    assert got["yield_per_ac"] == 50
    assert got["production"] == area * 50 / factor
    assert got["production"] != 1
    missing_area = pace_yield_production(fixture, "Soybeans", "United States", "2026", None, factor)
    assert missing_area["yield_per_ac"] == 50 and missing_area["production"] is None
    published = 124480
    base = pace_balance(8580, published, 680, 78210, 47360)
    paced = pace_balance(8580, got["production"], 680, 78210, 47360)
    assert abs((paced["end"] - base["end"]) - (got["production"] - published)) < 1e-6
    cotton = {"rows": [{
        "commodity": "Cotton", "country": "United States", "year": "2026", "yield_lb_ac": 900,
    }]}
    bales = pace_yield_production(cotton, "Cotton", "United States", "2026", 8000, 480, "yield_lb_ac")
    assert bales["production"] == 8000 * 900 / 480
    view = (ROOT / "js" / "pace_view.js").read_text(encoding="utf-8")
    assert "Model estimate (trend + condition)" in view
    phrase = view.split("function paceStatPhrase", 1)[1].split("function shipmentStats", 1)[0]
    assert "YTD " in phrase and "5-yr " in phrase and "Projection " in phrase
    assert "Need/wk" not in phrase and "4-wk" not in phrase
    assert "function paceHead" not in view
    assert "function canolaPaceSection" not in view
    assert "function usdaPaceSection" not in view
    assert "pace-canola" not in view and "pace-usda" not in view
    script = r"""
const api = require('./js/pace.js');
const area = 85900, factor = 36.7437;
const fixture = {rows:[{commodity:'Soybeans', country:'United States', year:'2026', yield_bu_ac:50, production_1000mt:1}]};
const got = api.paceYieldProduction(fixture, 'Soybeans', 'United States', '2026', area, factor, 'yield_bu_ac');
const none = api.paceYieldProduction(null, 'Soybeans', 'United States', '2026', area, factor, 'yield_bu_ac');
process.stdout.write(JSON.stringify({got:got, none:none}));
"""
    proc = subprocess.run(["node", "-e", script], cwd=ROOT, check=True, capture_output=True, text=True)
    js = json.loads(proc.stdout)
    assert js["none"] is None
    assert abs(js["got"]["production"] - got["production"]) < 1e-6
    assert js["got"]["yield_per_ac"] == 50
    labelled = {"rows": [{
        "commodity": "Soybeans", "country": "United States", "unit": "bu/acre",
        "model_yield": 52.77, "trend_yield": 53.0, "implied_production": 1,
    }, {
        "commodity": "Corn", "country": "United States", "unit": "bu/acre",
        "model_yield": None, "trend_yield": 183.0,
    }]}
    soy = pace_yield_production(labelled, "Soybeans", "United States", "2026", 85900, 36.7437)
    assert soy["yield_per_ac"] == 52.77
    assert abs(soy["production"] - 85900 * 52.77 / 36.7437) < 1e-6
    assert soy["production"] != 1
    assert pace_yield_production(labelled, "Corn", "United States", "2026", 88500, 39.368) is None


def test_negative_pace_ending_stocks_are_not_shown():
    from scripts.pace import pace_stocks
    short = pace_stocks(-600.3, -2.6)
    assert short["shortfall"] is True
    assert short["end"] is None and short["stu"] is None
    assert short["note"] == "Pace use exceeds supply"
    kept = pace_stocks(1868, 8.4)
    assert kept["shortfall"] is False and kept["end"] == 1868
    assert pace_stocks(None, 1) is None
    view = (ROOT / "js" / "pace_view.js").read_text(encoding="utf-8")
    assert "Pace use exceeds supply" in view
    assert "item.shortfall" in view
    proc = subprocess.run(
        ["node", "-e", "const p=require('./js/pace.js'); process.stdout.write(JSON.stringify(p.paceStocks(-600, -2)))"],
        cwd=ROOT, check=True, capture_output=True, text=True,
    )
    got = json.loads(proc.stdout)
    assert got["shortfall"] is True and got["note"] == "Pace use exceeds supply"


def test_pace_tables_are_gone_and_stats_sit_on_the_pace_cell():
    view = (ROOT / "js" / "pace_view.js").read_text(encoding="utf-8")
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "canolaPaceSection" not in html
    assert "usdaPaceSection" not in html
    assert "pace-canola" not in html and "pace-usda" not in html
    assert "paceButton()" not in html
    assert "compare-toggle" in html
    assert "exportStats" in view and "crushStats" in view and "useStats" in view
    assert "Fuel alcohol" in view and "Crush" in view
    assert "Early crop year, projection unreliable" in view
    canada = view.split("function canadaPacePack", 1)[1].split("function canadaPaceItem", 1)[0]
    assert "USDA" not in canada


def test_javascript_matches_the_python_fixture():
    job = {
        "pace": [3106.5, 7700, 17, 52, [308.5, 141.0, 202.1, 167.9], [float(v) for v in EXPORT_SHARES]],
        "early": [100, 400, 8, 52, [1, 2, 3, 4], [0.2, 0.2, 0.2, 0.2, 0.2]],
        "ending": {"bs": 100, "pr": 50, "im": 10, "dc": 40, "ex": 30},
        "ending_gap": {"bs": 100, "pr": None, "im": 10, "dc": 40, "ex": 30},
        "domestic": [14501, 14000, 10000],
        "weeks": [
            ["2026-12-03", "Jun 2026/May 2027"],
            ["2026-12-03", "Sep 2026/Aug 2027"],
            ["12/03/2026", "Oct 2026/Sep 2027"],
            ["2026-12-03", "Aug 2026/Jul 2027"],
        ],
    }
    cgc = json.loads((ROOT / "data" / "cgc.json").read_text())
    sd = json.loads((ROOT / "data" / "sd.json").read_text())
    forecast = sd["crops"]["canola"]["years"]["2026-2027"]["exp"]
    script = r"""
const api = require('./js/pace.js');
const fs = require('fs');
const job = JSON.parse(fs.readFileSync(process.argv[1], 'utf8'));
const out = {
  pace: api.paceMetrics(...job.pace),
  early: api.paceMetrics(...job.early),
  ending: api.paceEnding(job.ending),
  endingGap: api.paceEnding(job.ending_gap),
  domestic: api.canolaDomestic(...job.domestic),
  weeks: job.weeks.map(pair => api.esrWeek(pair[0], pair[1])),
  cgc: api.cgcPaceRow(job.cgc, 'exp_cy', 'exp_wk', job.forecast)
};
process.stdout.write(JSON.stringify(out));
"""
    payload = dict(job, cgc=cgc, forecast=forecast)
    path = ROOT / "tests" / "_pace_job.json"
    path.write_text(json.dumps(payload))
    try:
        proc = subprocess.run(
            ["node", "-e", script, str(path)],
            cwd=ROOT, check=True, capture_output=True, text=True,
        )
    finally:
        path.unlink(missing_ok=True)
    got = json.loads(proc.stdout)
    py = pace_metrics(*job["pace"])
    js_names = {"share_pct": "sharePct", "vs_pct": "vsPct"}
    for key in ("ytd", "pct", "share_pct", "projection", "needed", "avg4", "vs", "vs_pct"):
        assert abs(got["pace"][js_names.get(key, key)] - py[key]) < 1e-6
    live = cgc_pace_row(cgc, "exp_cy", "exp_wk", forecast)
    assert got["early"]["projection"] is None
    assert got["early"]["projectionReason"] == "early"
    assert got["early"]["pct"] == 25
    assert got["ending"]["end"] == 90
    assert got["endingGap"] is None
    assert got["domestic"] == 10501
    assert got["weeks"] == [27, 14, 10, 18]
    assert abs(got["cgc"]["projection"] - live["projection"]) < 1e-4


def test_pace_uses_national_crop_report_production():
    """Crop-report production is the stored national figure, not the acres passed in."""
    area = 23242.7
    yld = 38.14
    factor = 2204.62 / 50
    prod = round(area * yld / factor, 1)
    note = (
        "Model estimate. The yield is the SK/AB area-weighted average. "
        "Manitoba printed no provincial yield."
    )
    model = {"rows": [{
        "commodity": "Rapeseed/Canola", "country": "Canada", "year": "2026-2027",
        "yield_bu_ac": yld, "crop_report_yield_bu_ac": yld,
        "crop_report_production_1000mt": prod, "production_1000mt": 22537.5,
        "crop_report_note": note,
    }]}
    got = pace_yield_production(model, "Rapeseed/Canola", "Canada", "2026-2027", 19670.1, factor)
    assert got["production"] == prod
    assert got["basis"] == "crop reports"
    assert "Model estimate" in got["note"]
    script = r"""
const api = require('./js/pace.js');
const model = {rows:[{
  commodity:'Rapeseed/Canola', country:'Canada', year:'2026-2027',
  yield_bu_ac:38.14, crop_report_yield_bu_ac:38.14,
  crop_report_production_1000mt:%s, production_1000mt:22537.5,
  crop_report_note:%s
}]};
const got = api.paceYieldProduction(model, 'Rapeseed/Canola', 'Canada', '2026-2027', 19670.1, %s, 'yield_bu_ac');
process.stdout.write(JSON.stringify(got));
""" % (prod, json.dumps(note), factor)
    proc = subprocess.run(["node", "-e", script], cwd=ROOT, check=True, capture_output=True, text=True)
    js = json.loads(proc.stdout)
    assert js["production"] == prod
    assert js["basis"] == "crop reports"


def test_yield_panel_is_gone_and_the_pace_hover_keeps_the_breakdown():
    desk = (ROOT / "js" / "desk.js").read_text(encoding="utf-8")
    assert "function renderYield" not in desk
    assert "Yield model" not in desk
    assert "renderYield(" not in desk
    assert "box.remove()" in desk
    view = (ROOT / "js" / "pace_view.js").read_text(encoding="utf-8")
    assert "item.breakdown" in view
    model = json.loads((ROOT / "data" / "yield_model.json").read_text(encoding="utf-8"))
    script = r"""
const api = require('./js/pace.js');
const model = JSON.parse(require('fs').readFileSync(process.argv[1], 'utf8'));
const by = {};
model.rows.forEach(row => { by[row.commodity] = api.yieldBreakdown(row); });
process.stdout.write(JSON.stringify(by));
"""
    proc = subprocess.run(
        ["node", "-e", script, str(ROOT / "data" / "yield_model.json")],
        cwd=ROOT, check=True, capture_output=True, text=True,
    )
    got = json.loads(proc.stdout)
    canola = got["Rapeseed/Canola"]
    assert canola.startswith("Model estimate.")
    assert "Used: crop reports 38.14" in canola
    assert "Trend 42.75" in canola
    assert "Saskatchewan 38.3 (67.3%)" in canola
    assert "Alberta 37.8 (32.7%)" in canola
    assert "Manitoba printed no provincial yield." in canola
    assert "Official 41.75" in canola
    assert "No condition model." in canola
    assert "thousand tonnes" not in canola
    soy = got["Soybeans"]
    assert "Used: condition model 52.77" in soy
    assert "n=7" in soy
    assert "Trend 53" in soy
    assert "Official 53.3" in soy
    assert "No condition model." not in soy
    corn = got["Corn"]
    assert "Used: official 179.6" in corn
    assert "Trend 183" in corn
    assert "No condition model." in corn
    assert "Official 179.6." not in corn
