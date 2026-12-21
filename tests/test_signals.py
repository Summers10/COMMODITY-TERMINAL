"""The summary signals have to come back out of their own inputs."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_builder():
    spec = importlib.util.spec_from_file_location("build_signals", ROOT / "scripts" / "build_signals.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_freshness_table_lists_every_live_feed_from_its_file():
    module = load_builder()
    doc = module.build()
    rows = {row["feed"]: row for row in doc["freshness"]}
    expected = [
        "PSD / WASDE",
        "CFTC",
        "Export sales",
        "EIA energy stocks",
        "Cattle on feed",
        "Hogs and Pigs",
        "CGC",
        "AAFC",
        "StatCan canola S&D",
        "Weather",
        "Weather production shares",
        "NASS soy crush / meal / soyoil",
        "NASS corn for ethanol",
        "EIA weekly fuel ethanol",
        "MPOB Malaysia palm",
        "ABS Australia canola exports",
        "Seasonal",
    ]
    assert [row["feed"] for row in doc["freshness"]] == expected
    assert "Cattle inventory" not in rows
    assert "WASDE" not in rows
    assert "EIA" not in rows

    psd = json.loads((ROOT / "data" / "psd_data.json").read_text())
    cftc = json.loads((ROOT / "data" / "cftc_data.json").read_text())
    exports = json.loads((ROOT / "data" / "export_sales.json").read_text())
    energy = json.loads((ROOT / "data" / "energy.json").read_text())
    cattle = json.loads((ROOT / "data" / "cattle.json").read_text())
    hogs = json.loads((ROOT / "data" / "hogs.json").read_text())
    cgc = json.loads((ROOT / "data" / "cgc.json").read_text())
    sd = json.loads((ROOT / "data" / "sd.json").read_text())
    weather = json.loads((ROOT / "data" / "weather_data.json").read_text())
    shares = json.loads((ROOT / "data" / "region_shares.json").read_text())
    processing = json.loads((ROOT / "data" / "processing.json").read_text())
    palm = json.loads((ROOT / "data" / "palm.json").read_text())
    abs_canola = json.loads((ROOT / "data" / "abs_canola.json").read_text())

    last_cftc = None
    for node in (cftc.get("codes") or {}).values():
        if node.get("rows"):
            last_cftc = node["rows"][-1][0]
            break
    corn = exports["commodities"]["CORN - UNMILLED"]["total"]
    ethanol = processing["ethanol"]
    ethanol_week = (ethanol.get("production") or {}).get("week") or ethanol["weeks"][-1]["week"]

    sources = {
        "PSD / WASDE": psd["_meta"]["wasde_release"],
        "CFTC": last_cftc,
        "Export sales": corn["period_ending"],
        "EIA energy stocks": energy["series"][0]["period"],
        "Cattle on feed": cattle["on_feed"][-1]["released"],
        "Hogs and Pigs": hogs["latest"]["released"],
        "CGC": cgc["latest_date"],
        "AAFC": sd["aafc"]["date"],
        "StatCan canola S&D": sd["statcan"]["latest"],
        "Weather": weather["_meta"]["fetched_at"],
        "Weather production shares": shares["fetched_at"],
        "NASS soy crush / meal / soyoil": processing["soy"]["release"],
        "NASS corn for ethanol": processing["corn_alcohol"]["release"],
        "EIA weekly fuel ethanol": ethanol_week,
        "MPOB Malaysia palm": palm["latest_period"],
        "ABS Australia canola exports": abs_canola["latest_period"],
    }
    for feed, raw in sources.items():
        assert rows[feed]["as_of"] == module.freshness_as_of(raw), feed
        assert rows[feed]["as_of"], feed

    missing = module.feed_freshness(module.load_config(), None, None, None, None, None, None, None, None)
    assert all(row["as_of"] is None for row in missing if row["feed"] != "Seasonal")


def test_abs_freshness_cadence_covers_the_scheduled_release_gap():
    """ABS months are stamped at month end. The next print can land more than 45 days later."""
    from datetime import date

    module = load_builder()
    cfg = module.load_config()
    cadence = cfg["cadence_days"]["abs"]
    # Month-end to the next ABS International Trade in Goods release, then a few days of grace.
    gaps = [
        (date(2026, 10, 31), date(2027, 1, 11)),  # November 2026 on 11 Jan 2027
        (date(2026, 11, 30), date(2027, 2, 4)),   # December 2026 on 4 Feb 2027
        (date(2026, 12, 31), date(2027, 3, 4)),   # January 2027 on 4 Mar 2027
        (date(2027, 1, 31), date(2027, 4, 1)),    # February 2027 on 1 Apr 2027
        (date(2027, 2, 28), date(2027, 5, 6)),    # March 2027 on 6 May 2027
    ]
    assert (date(2027, 1, 11) - date(2026, 10, 31)).days == 72
    for month_end, release in gaps:
        # Stay current through the scheduled release day and four more days.
        assert (release - month_end).days + 4 <= cadence
    # October 2026 stays current on 15 Jan 2027 and turns stale on 16 Jan if November is missing.
    assert (date(2027, 1, 15) - date(2026, 10, 31)).days == cadence
    assert (date(2027, 1, 16) - date(2026, 10, 31)).days > cadence
    assert cadence == 76
    # Signal cells do not use the ABS cadence. Only the freshness row does.
    source = (ROOT / "scripts" / "build_signals.py").read_text(encoding="utf-8")
    assert 'cadence.get("abs")' in source
    assert '"abs", cfg' not in source
    rows = {row["feed"]: row for row in module.build()["freshness"]}
    assert rows["ABS Australia canola exports"]["cadence_days"] == 76
    assert rows["MPOB Malaysia palm"]["cadence_days"] == cfg["cadence_days"]["palm"]
    saved = json.loads((ROOT / "data" / "signals.json").read_text())
    saved_abs = next(row for row in saved["freshness"] if row["feed"] == "ABS Australia canola exports")
    assert saved_abs["cadence_days"] == 76
    assert saved["config"]["cadence_days"]["abs"] == 76


def test_saved_signals_match_a_fresh_build():
    from datetime import date
    module = load_builder()
    saved = json.loads((ROOT / "data" / "signals.json").read_text())
    # Seasonal windows move with the calendar. Rebuild as of the day the file
    # was written so a later date does not fail the comparison by itself.
    stamp = (saved.get("generated_at") or "")[:10]
    if stamp:
        module.TODAY = date.fromisoformat(stamp)
    fresh = module.build()
    assert fresh["sections"] == saved["sections"]
    assert fresh["rules"] == saved["rules"]
    assert fresh["config"] == saved["config"]


def test_each_signal_replays_and_there_is_no_row_total():
    module = load_builder()
    cfg = module.load_config()
    doc = json.loads((ROOT / "data" / "signals.json").read_text())
    rules = " ".join(rule["text"] for rule in doc["rules"])
    assert "pale amber" not in rules
    assert "Neutral has no colour" in rules
    assert "no row total" in rules
    grains = next(s for s in doc["sections"] if s["id"] == "grains")
    oilseeds = next(s for s in doc["sections"] if s["id"] == "oilseeds")
    assert [r["label"] for r in grains["rows"]] == [
        "Corn", "Wheat (Chicago SRW)", "Wheat (KC HRW)", "Wheat (MGEX)",
    ]
    assert [r["label"] for r in oilseeds["rows"]][0] == "Soybeans"
    assert "Soybeans" not in [r["label"] for r in grains["rows"]]
    assert "verdict" not in rules.lower()
    for section in doc["sections"]:
        assert "score" not in section
        assert section["groups"]
        for item in section["rows"]:
            assert "score" not in item
            assert "fund" not in item
            assert "mm" not in item
            for sig in item["signals"].values():
                if sig["state"]:
                    assert module.rescore(sig["rule_id"], sig["inputs"], cfg) == sig["state"]
                    assert sig["text"]
                    for word in ("Bullish", "Bearish", "Neutral"):
                        assert word not in sig["text"]
                else:
                    assert sig["text"] is None
            seasonal = item["signals"].get("seasonal")
            if seasonal and seasonal["state"]:
                weeks = seasonal["inputs"]["weeks"]
                assert len(weeks) == 5
                assert abs(sum(w["score"] for w in weeks) / 5 - seasonal["inputs"]["average"]) < 1e-6
                assert "Typed seasonal scores, last reviewed" in seasonal["detail"]


def test_cattle_rows_score_their_own_inputs():
    module = load_builder()
    cfg = module.load_config()
    book = json.loads((ROOT / "data" / "cattle.json").read_text())
    feed = book["on_feed"][-1]
    inventory = [
        row for row in book["inventory"]
        if (row.get("outside_feedlots") or {}).get("pct_of_year_ago") is not None
    ]
    latest = max(inventory, key=lambda row: row["as_of"])
    doc = module.build()
    cattle = next(section for section in doc["sections"] if section["id"] == "cattle")
    assert [col["label"] for col in cattle["columns"][:2]] == ["Supply", "Pipeline"]
    live = next(row for row in cattle["rows"] if row["label"] == "Live cattle")["signals"]
    feeder = next(row for row in cattle["rows"] if row["label"] == "Feeder cattle")["signals"]
    assert live["supply"]["caption"] == "On feed"
    assert live["pipeline"]["caption"] == "Marketings"
    assert feeder["supply"]["caption"] == "Outside feedlots"
    assert feeder["pipeline"]["caption"] == "Placements"
    assert live["supply"]["rule_id"] == "cattle_yoy"
    assert live["supply"]["inputs"]["pct"] == feed["on_feed"]["pct_of_year_ago"]
    assert live["pipeline"]["rule_id"] == "cattle_yoy"
    assert live["pipeline"]["inputs"]["pct"] == feed["marketings"]["pct_of_year_ago"]
    assert feeder["pipeline"]["rule_id"] == "cattle_demand"
    assert feeder["pipeline"]["inputs"]["pct"] == feed["placements"]["pct_of_year_ago"]
    assert feeder["supply"]["rule_id"] == "cattle_yoy"
    assert feeder["supply"]["inputs"]["pct"] == latest["outside_feedlots"]["pct_of_year_ago"]
    assert module.rescore("cattle_yoy", {"pct": 95}, cfg) == "bullish"
    assert module.rescore("cattle_yoy", {"pct": 99}, cfg) == "neutral"
    assert module.rescore("cattle_demand", {"pct": 93}, cfg) == "bearish"
    assert module.rescore("cattle_demand", {"pct": 103}, cfg) == "bullish"
    feeds = [row["feed"] for row in doc["freshness"]]
    assert "Cattle inventory" not in feeds
    assert "Cattle on feed" in feeds


def test_outside_feedlots_uses_the_printed_percent():
    from scripts.fetch_cattle import parse_outside_feedlots
    july = (
        "The total of calves under 500 pounds and other heifers and steers over 500 pounds "
        "(outside of feedlots), at 33.6 million head, is down 1 percent from the 33.8 million head on July 1, 2025."
    )
    january = (
        "The total of calves under 500 pounds and other heifers and steers over 500 pounds "
        "(outside of feedlots), at 24.5 million head, was 1 percent above January 1, 2025."
    )
    july_row = parse_outside_feedlots(july)
    january_row = parse_outside_feedlots(january)
    assert july_row["pct_of_year_ago"] == 99
    assert july_row["current_million"] == 33.6
    assert july_row["year_ago_million"] == 33.8
    assert january_row["pct_of_year_ago"] == 101
    assert january_row["year_ago_million"] is None
    assert parse_outside_feedlots("no such sentence") is None


def test_a_stale_input_becomes_a_dash():
    module = load_builder()
    cfg = module.load_config()
    stale = module.cell("bullish", "mm_flow", "2020-01-01", {"change_1w": 10, "change_4w": 20}, "old", "cftc", cfg)
    assert stale["state"] is None
    assert "stale" in stale["reason"]


def test_late_december_seasonal_wraps_into_january():
    module = load_builder()
    weeks = module.load_seasonals()["weeks"]
    labels = module.seasonal_week_labels(weeks, module.date(2026, 12, 28))
    assert labels == ["Dec 28", "Dec 29", "Jan 05", "Jan 12", "Jan 19"]


def test_seasonal_scores_do_not_expire():
    module = load_builder()
    cfg = module.load_config()
    assert "seasonal" not in cfg["cadence_days"]
    kept = module.cell("neutral", "seasonal", "2020-01-01", {"average": 0.4}, "kept", None, cfg)
    assert kept["state"] == "neutral"
    assert kept["text"]


def test_thresholds_are_the_config_file():
    cfg = json.loads((ROOT / "config" / "signals.json").read_text())
    assert cfg["stu_bull_pct"] == 33
    assert cfg["stu_bear_pct"] == 67
    assert cfg["mm_ext_long_pct"] == 85
    assert cfg["mm_ext_short_pct"] == 15
    assert cfg["energy_vs_avg_pct"] == 3
    assert cfg["cattle_yoy_low"] == 98
    assert cfg["cattle_yoy_high"] == 102
    assert cfg["seasonal_score_bull"] == 1
    assert cfg["seasonal_score_bear"] == -1
    assert cfg["neutral_fill"] is False
    assert "score_supportive" not in cfg
    assert "score_bearish" not in cfg


def test_world_softs_stocks_to_use_is_ending_over_domestic():
    """World stocks/use is ending stocks divided by domestic use, not by use plus exports.

    The World row is the USDA PSD world aggregate. The percentile is that ratio
    against every year on the world sheet, including the current year.
    """
    psd = json.loads((ROOT / "data" / "psd_data.json").read_text())
    signals = json.loads((ROOT / "data" / "signals.json").read_text())
    softs = next(s for s in signals["sections"] if s["id"] == "softs")
    module = load_builder()
    for label, comm in (("Coffee", "Coffee"), ("Sugar", "Sugar"), ("Cotton", "Cotton")):
        world = psd[comm]["World"]
        years = sorted(int(y) for y in world if str(y).isdigit())
        series = []
        for year in years:
            row = world[str(year)]
            domestic = row["dc"]
            ending = row["es"]
            assert domestic and ending is not None
            # Exports are recorded, and they are not part of the world denominator.
            assert row.get("ex") is not None
            series.append((year, 100.0 * ending / domestic))
        values = [v for _, v in series]
        pct = module.page_stu_percentile(values)
        cell = next(r for r in softs["rows"] if r["label"] == label)["signals"]["stu"]
        assert cell["inputs"]["stu"] == round(series[-1][1], 4)
        assert cell["inputs"]["history"] == [round(v, 4) for v in values]
        assert cell["inputs"]["percentile"] == round(pct, 4)
        assert cell["inputs"]["ending_stocks"] == world[str(series[-1][0])]["es"]


def test_summary_percentile_matches_the_fundamentals_page():
    """The summary rank is the page rank: every year on that sheet, current year included."""
    module = load_builder()
    psd = json.loads((ROOT / "data" / "psd_data.json").read_text())
    sd = json.loads((ROOT / "data" / "sd.json").read_text())
    doc = json.loads((ROOT / "data" / "signals.json").read_text())
    rows = {item["label"]: item for section in doc["sections"] for item in section["rows"]}

    def page_pct(comm, country, world):
        node = psd[comm][country]
        values = []
        for year in sorted(y for y in node if str(y).isdigit()):
            stu = module.stu_of(node[year], world)
            if stu is not None:
                values.append(stu)
        return module.page_stu_percentile(values)

    checks = [
        ("Corn", "Corn", "United States", False),
        ("Soybeans", "Soybeans", "United States", False),
        ("Wheat (Chicago SRW)", "Wheat", "United States", False),
        ("Wheat (KC HRW)", "Wheat", "United States", False),
        ("Wheat (MGEX)", "Wheat", "United States", False),
        ("Soybean meal", "Soybean Meal", "United States", False),
        ("Soybean oil", "Soybean Oil", "United States", False),
        ("Coffee", "Coffee", "World", True),
        ("Sugar", "Sugar", "World", True),
        ("Cotton", "Cotton", "World", True),
    ]
    for label, comm, country, world in checks:
        cell = rows[label]["signals"]["stu"]
        assert cell["inputs"]["percentile"] == round(page_pct(comm, country, world), 4)
    crop = sd["crops"]["canola"]
    cols = module.canola_sheet_years(crop)
    values = [crop["years"][key]["su"] for key in cols]
    canola = rows["Canola"]["signals"]["stu"]
    assert canola["inputs"]["percentile"] == round(module.page_stu_percentile(values), 4)
    assert canola["inputs"]["history"][-1] == round(values[-1], 4)
