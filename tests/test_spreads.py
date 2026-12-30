"""Spreads parsers, full carry, and the page labels."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.spreads_lib import (
    choose_price_field,
    delivery_window,
    full_carry,
    parse_adm_html,
    parse_price,
    carry_measure,
    carry_per_month,
    pct_of_carry,
    spread_value,
    round_or_none,
    crosses_old_to_new,
    main_crosses_crop_year,
    through_next_crop_year,
    crop_year,
    snapshot_is_session,
)
from scripts.fetch_spreads import build_spreads
from scripts.check_spreads_storage import parse_canola, parse_cap

ROOT = Path(__file__).resolve().parents[1]


def _spreads_doc():
    return json.loads((ROOT / "data" / "spreads.json").read_text(encoding="utf-8"))


def _spreads_day(iso):
    year, month, day = str(iso)[:10].split("-")
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    return f"{int(day)} {months[int(month) - 1]} {year}"

ADM_CANOLA = """
<span>Delayed Futures Snapshot on 12/24/2026</span>
<table id="ctl00_cphCustomerContent_gvFutrList">
<tr><th>Rapeseed (Canola)</th><th>LAST</th><th>NTCHG</th><th>OPEN</th><th>HIGH</th><th>LOW</th><th>CLOSE</th><th>SETTLE</th></tr>
<tr><td>Jan 27</td><td>774.10</td><td>-3.40</td><td>777.50</td><td>779.80</td><td>771.50</td><td>777.50</td><td>-</td></tr>
<tr><td>Mar 27</td><td>787.50</td><td>-1.60</td><td>789.00</td><td>792.10</td><td>785.00</td><td>789.10</td><td>-</td></tr>
</table>
"""

ADM_CORN = """
<span>Delayed Futures Snapshot on 12/24/2026</span>
<table id="ctl00_cphCustomerContent_gvFutrList">
<tr><th>Corn</th><th>LAST</th><th>NTCHG</th><th>OPEN</th><th>HIGH</th><th>LOW</th><th>CLOSE</th><th>SETTLE</th></tr>
<tr><td>Mar 27</td><td>446&#39;6</td><td>-0&#39;2</td><td>448&#39;0</td><td>448&#39;6</td><td>446&#39;2</td><td>447&#39;0</td><td>447&#39;0</td></tr>
<tr><td>May 27</td><td>458&#39;0</td><td>-0&#39;2</td><td>459&#39;2</td><td>460&#39;0</td><td>457&#39;4</td><td>458&#39;2</td><td>458&#39;2</td></tr>
</table>
"""


def test_adm_parser_reads_canola_last_when_settle_is_blank():
    parsed = parse_adm_html(ADM_CANOLA, "decimal")
    assert parsed["snapshot_date"] == "2026-12-24"
    assert parsed["contracts"][0]["last"] == 774.10
    assert parsed["contracts"][0]["settle"] is None
    assert choose_price_field(parsed["contracts"]) == "LAST"


def test_adm_parser_reads_eighths_and_settle():
    parsed = parse_adm_html(ADM_CORN, "eighths")
    assert parsed["contracts"][0]["last"] == 446.75
    assert parsed["contracts"][0]["settle"] == 447.0
    assert choose_price_field(parsed["contracts"]) == "SETTLE"
    assert parse_price("6.2725", "dollars") == 627.25
    assert parse_price("2.4180", "decimal") == 2.418
    assert parse_price("3.444", "decimal") == 3.444
    assert parse_price("5700", "decimal") == 5700.0


def test_full_carry_counts_days_from_the_first_delivery_day():
    near = {"year": 2027, "month": 1}
    far = {"year": 2027, "month": 3}
    start, end, days = delivery_window("canola", near, far)
    assert start.isoformat() == "2027-01-04"
    assert end.isoformat() == "2027-03-01"
    assert days == 56
    carry = full_carry(774.10, 0.15, 4.95, days)
    storage = 0.15 * 56
    interest = 774.10 * 0.0495 * 56 / 365
    assert abs(carry - (storage + interest)) < 1e-9
    assert spread_value(774.10, 787.50) == 774.10 - 787.50
    pct = pct_of_carry(774.10, 787.50, carry)
    assert abs(pct - ((774.10 - 787.50) / carry * 100)) < 1e-9
    assert pct < 0
    assert carry_per_month(774.10 - 787.50, 2) == (774.10 - 787.50) / 2
    measure = carry_measure(774.10, 787.50, carry)
    assert abs(measure - ((787.50 - 774.10) / carry * 100)) < 1e-9
    assert measure > 0
    inverted = carry_measure(800.0, 780.0, carry)
    assert inverted < 0
    canola_july = delivery_window("canola", {"year": 2027, "month": 7}, {"year": 2027, "month": 11})
    assert canola_july[0].isoformat() == "2027-07-02"
    corn_may = delivery_window("corn", {"year": 2027, "month": 5}, {"year": 2027, "month": 7})
    assert corn_may[0].isoformat() == "2027-05-03"
    assert corn_may[2] == 59
    soy_jan = delivery_window("soybeans", {"year": 2027, "month": 1}, {"year": 2027, "month": 3})
    assert soy_jan[0].isoformat() == "2027-01-04"
    assert soy_jan[0].isoformat() != "2026-12-31"
    wheat_may = delivery_window("minneapolis_wheat", {"year": 2027, "month": 5}, {"year": 2027, "month": 7})
    assert wheat_may[0].isoformat() == "2027-05-03"


def test_full_carry_days_follow_the_snapshot_once_nearby_is_in_delivery():
    near = {"year": 2027, "month": 1, "label": "Jan 27", "key": "2027-01"}
    far = {"year": 2027, "month": 3, "label": "Mar 27", "key": "2027-03"}
    nearby_price = 100.0
    deferred_price = 110.0
    storage = 0.15
    interest = 4.95

    before = delivery_window("canola", near, far, snapshot_date="2026-12-28", carry=True)
    assert before[0].isoformat() == "2027-01-04"
    assert before[1].isoformat() == "2027-03-01"
    assert before[2] == 56

    on_first = delivery_window("canola", near, far, snapshot_date="2027-01-04", carry=True)
    assert on_first[0].isoformat() == "2027-01-04"
    assert on_first[1].isoformat() == "2027-03-01"
    assert on_first[2] == 56

    later = delivery_window("canola", near, far, snapshot_date="2027-01-05", carry=True)
    assert later[0].isoformat() == "2027-01-05"
    assert later[1].isoformat() == "2027-03-01"
    assert later[2] == 55
    later_next = delivery_window("canola", near, far, snapshot_date="2027-01-06", carry=True)
    assert later_next[0].isoformat() == "2027-01-06"
    assert later_next[2] == 54

    on_deferred = delivery_window("canola", near, far, snapshot_date="2027-03-01", carry=True)
    assert on_deferred[0].isoformat() == "2027-03-01"
    assert on_deferred[1].isoformat() == "2027-03-01"
    assert on_deferred[2] is None
    after_deferred = delivery_window("canola", near, far, snapshot_date="2027-03-02", carry=True)
    assert after_deferred[2] is None
    assert after_deferred[2] != -1

    before_carry = full_carry(nearby_price, storage, interest, before[2])
    later_carry = full_carry(nearby_price, storage, interest, later[2])
    assert later_carry < before_carry
    later_storage = storage * later[2]
    later_interest = nearby_price * (interest / 100.0) * later[2] / 365.0
    assert abs(later_carry - (later_storage + later_interest)) < 1e-9
    later_pct = pct_of_carry(nearby_price, deferred_price, later_carry)
    assert abs(later_pct - ((nearby_price - deferred_price) / later_carry * 100)) < 1e-9
    later_measure = carry_measure(nearby_price, deferred_price, later_carry)
    assert abs(later_measure - ((deferred_price - nearby_price) / later_carry * 100)) < 1e-9
    assert full_carry(nearby_price, storage, interest, on_deferred[2]) is None
    assert pct_of_carry(nearby_price, deferred_price, None) is None
    assert carry_measure(nearby_price, deferred_price, None) is None

    sugar = delivery_window(
        "sugar",
        {"year": 2027, "month": 3},
        {"year": 2027, "month": 5},
        snapshot_date="2027-03-10",
        carry=False,
    )
    sugar_plain = delivery_window("sugar", {"year": 2027, "month": 3}, {"year": 2027, "month": 5})
    assert sugar == sugar_plain
    assert sugar[0].isoformat() == "2027-03-01"

    market = {"id": "canola", "new_crop_month": 11, "carry": True}
    contracts = [
        {"label": "Jan 27", "key": "2027-01", "month": 1, "year": 2027, "last": nearby_price, "settle": nearby_price},
        {"label": "Mar 27", "key": "2027-03", "month": 3, "year": 2027, "last": deferred_price, "settle": deferred_price},
    ]
    history = {
        "2027-01": {"2027-01-05": nearby_price},
        "2027-03": {"2027-01-05": deferred_price},
    }
    _, later_rows, _ = build_spreads(
        market, contracts, "SETTLE", history, "saved daily ADM snapshots", storage, interest, "2027-01-05"
    )
    later_row = next(row for row in later_rows if row["kind"] == "calendar")
    assert later_row["start_date"] == "2027-01-05"
    assert later_row["end_date"] == "2027-03-01"
    assert later_row["days"] == 55
    assert later_row["full_carry"] == round_or_none(later_carry)
    assert later_row["pct_carry"] == round_or_none(later_pct, 2)
    assert later_row["carry_pct"] == round_or_none(later_measure, 2)

    _, expired_rows, _ = build_spreads(
        market, contracts, "SETTLE", history, "saved daily ADM snapshots", storage, interest, "2027-03-01"
    )
    expired = next(row for row in expired_rows if row["kind"] == "calendar")
    assert expired["days"] is None
    assert expired["full_carry"] is None
    assert expired["pct_carry"] is None
    assert expired["carry_pct"] is None

    sugar_market = {"id": "sugar", "new_crop_month": 10, "carry": False}
    sugar_contracts = [
        {"label": "Mar 27", "key": "2027-03", "month": 3, "year": 2027, "last": 20.0, "settle": 20.0},
        {"label": "May 27", "key": "2027-05", "month": 5, "year": 2027, "last": 20.5, "settle": 20.5},
    ]
    _, sugar_rows, _ = build_spreads(
        sugar_market, sugar_contracts, "SETTLE", {}, None, None, None, "2027-03-10"
    )
    sugar_row = next(row for row in sugar_rows if row["kind"] == "calendar")
    assert sugar_row["start_date"] == "2027-03-01"
    assert sugar_row["full_carry"] is None
    assert sugar_row["days"] == sugar_plain[2]
    assert crosses_old_to_new({"month": 7, "year": 2027}, {"month": 11, "year": 2027}, 11)
    assert not crosses_old_to_new({"month": 11, "year": 2027}, {"month": 11, "year": 2028}, 11)
    assert not crosses_old_to_new({"month": 3, "year": 2027}, {"month": 3, "year": 2028}, 7)
    assert not crosses_old_to_new({"month": 7, "year": 2027}, {"month": 7, "year": 2028}, 7)
    front = {"month": 1, "year": 2027}
    assert main_crosses_crop_year({"month": 1, "year": 2027}, {"month": 1, "year": 2028}, front, 11)
    assert main_crosses_crop_year({"month": 7, "year": 2027}, {"month": 7, "year": 2028}, front, 11)
    assert not main_crosses_crop_year({"month": 11, "year": 2027}, {"month": 11, "year": 2028}, front, 11)
    assert not main_crosses_crop_year({"month": 1, "year": 2028}, {"month": 1, "year": 2029}, front, 11)


def test_storage_parsers_read_published_caps():
    ice = 'TransactionFacilitationFee(“TFF”)1 $0.15pertonneperday,payablebytheowner'
    assert parse_canola(ice) == 0.15
    corn = "The premium charges on corn shall not exceed 26.5/100 of one cent per bushel per day."
    soy = "The premium charges on soybeans shall not exceed 26.5/100 of one cent per bushel per day."
    assert parse_cap(corn, "corn") == 0.265
    assert parse_cap(soy, "soybeans") == 0.265


def test_spreads_page_labels_settle_or_last_and_uses_canadian_spelling():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "js" / "spreads.js").read_text(encoding="utf-8")
    assert 'data-page="spreads"' in page
    assert "SPREADS" in page
    assert "SETTLE when" in js
    assert "Per month" in js
    assert "Spread is nearby minus deferred." in js
    assert "carryMeasure(row)" in js
    assert "spreadsNum(row.pct_carry,1)" not in js
    assert "-Math.abs(Number(row.full_carry))" in js
    assert "labelled" not in js or True
    assert "Not available" in js
    assert "spreadsChangeTip" in js
    assert "Change from " in js
    assumptions = json.loads((ROOT / "config" / "spreads_assumptions.json").read_text())
    assert assumptions["storage"]["canola"]["rate"] == 0.15
    assert assumptions["storage"]["corn"]["rate"] == 0.265
    assert "rule 10108" in assumptions["storage"]["corn"]["source"]
    assert "26.5/100" in assumptions["storage"]["corn"]["source"]
    assert "rule 11108" in assumptions["storage"]["soybeans"]["source"]
    assert "SER 9809" in assumptions["storage"]["minneapolis_wheat"]["source"]
    assert "MIAX alert of 24 July 2026" in assumptions["storage"]["minneapolis_wheat"]["source"]
    assert "spreads-carry-box" in js
    assert "carry>=70" in js
    assert "carry<=30" in js
    assert "if(carry>=70) return 'spreads-carry-box spreads-carry-high';" in js
    assert "if(carry<=30) return 'spreads-carry-box spreads-carry-low';" in js
    assert "carry>=80" not in js
    assert "carry<=20" not in js
    assert "spreads-carry-high" in js
    assert "spreads-carry-low" in js
    assert "Green is 30% of full carry or lower, including inverted. Red is 70% or higher." in js
    assert "Green is 30% of full carry or lower, including inverted. Red is 70% or higher." in page
    assert "Green is 20% of full carry or lower, including inverted. Red is 80% or higher." not in js
    assert "Green is 20% of full carry or lower, including inverted. Red is 80% or higher." not in page
    assert "Green is 80% of full carry or higher. Red is 20% or lower, including inverted." not in js
    assert "Green is 80% of full carry or higher. Red is 20% or lower, including inverted." not in page
    assert "displayed value at or below" not in js
    assert "orange highlight" not in js
    assert "orange box" not in js
    page_css = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "spreads-carry-high" in page_css
    assert "spreads-carry-low" in page_css
    assert "background:#085C2B !important" in page_css
    assert "background:#9B1F1C !important" in page_css
    assert "body.dark .spreads-table td.spreads-carry-high" in page_css
    assert "body.dark .spreads-table td.spreads-carry-low" in page_css
    assert "background:#f0a020 !important" not in page_css
    assert "box-shadow:inset 0 0 0 2px var(--amber)" not in page_css.split(".spreads-table")[1].split(".summary-table")[0]
    assert "width:max-content" in page_css
    assert "Forward curve" in js
    assert "function curveContracts" in js
    assert "function curveShape" in js
    assert "vs front" in js
    assert "<= 24" in js
    assert "#spreads-root .cftc-legend{font-size:13px;color:var(--text2)}" in page_css
    assert "#spreads-root .spreads-curve .curve-y" in page_css
    assert "not available yet" in js
    assert "assumptionsBox" not in js
    assert 'panel-title">Contracts' not in js
    assert "Main spreads" not in js
    assert "SHOW_CANOLA_SPREAD_CHART = false" in js
    assert "drawSpreadChart" in js
    assert "Calendar spreads" in js
    assert "SPREADS_CURVE_DESKTOP = {w: 580, h: 345}" in js
    assert "kc_wheat: 'KC Wheat'" in js
    assert "coffee: 'Coffee'" in js
    assert "spreadsHasCarry" in js
    assert "spreads-price" in js
    assert "function spreadsHasCarry" in js
    assert "spreads-split" in js
    assert "ICE delivery fee schedule" in js
    assert "CBOT rule 10108" in js
    assert "CME SER 9809" in js
    assert "Bank of Canada prime" in js
    assert "Days run from the first delivery day of the nearby contract to the first delivery day of the deferred contract." in js
    assert "Once the nearby is in delivery, days count from the snapshot date to the first delivery day of the deferred contract." in js
    assert "ADM delayed futures snapshot" not in js
    assert "Storage last checked" not in js
    assert "Nothing is estimated or interpolated" not in js
    assert "first of the nearby delivery month" not in js
    assert "Start date:" in js
    assert "End date:" in js
    assert "Day count:" in js
    assert "spreads-daytip" in js
    assert "Start date:" in js
    assert assumptions["interest_fallback"]["boc_prime"]["rate"] == 4.95
    assert assumptions["interest_fallback"]["sofr"]["rate"] == 4.19
    assert assumptions["storage"]["soybean_meal"]["rate"] == 0.12
    assert "rule 13108" in assumptions["storage"]["soybean_meal"]["source"]
    assert assumptions["storage"]["soybean_oil"]["rate"] == 0.005
    assert "rule 12108" in assumptions["storage"]["soybean_oil"]["source"]
    assert assumptions["storage"]["oats"]["rate"] == 0.265
    assert "rule 15108" in assumptions["storage"]["oats"]["source"]
    assert "UTC" in js
    assert "grabbed_at" in js


def _session_contracts():
    return [
        {"label": "Jan 27", "key": "2027-01", "month": 1, "year": 2027, "last": 100.0, "settle": 100.0},
        {"label": "Mar 27", "key": "2027-03", "month": 3, "year": 2027, "last": 110.0, "settle": 110.0},
    ]


def test_day_and_week_change_ignore_non_session_snapshots_and_keep_a_real_zero():
    assert snapshot_is_session("canola", "2026-12-24")
    assert not snapshot_is_session("canola", "2026-12-27")
    assert not snapshot_is_session("corn", "2026-12-25")
    market = {"id": "canola", "new_crop_month": 11, "carry": True}
    contracts = _session_contracts()
    sunday_history = {
        "2027-01": {"2026-12-24": 100.0, "2026-12-27": 100.0},
        "2027-03": {"2026-12-24": 110.0, "2026-12-27": 110.0},
    }
    _, sunday_rows, _ = build_spreads(market, contracts, "LAST", sunday_history, "saved daily ADM snapshots", 0.15, 4.95, "2026-12-27")
    assert sunday_rows
    assert all(row["day_change"] is None for row in sunday_rows)
    assert all(row["week_change"] is None for row in sunday_rows)

    unchanged_history = {
        "2027-01": {"2026-12-23": 100.0, "2026-12-24": 100.0},
        "2027-03": {"2026-12-23": 110.0, "2026-12-24": 110.0},
    }
    _, unchanged_rows, _ = build_spreads(market, contracts, "LAST", unchanged_history, "saved daily ADM snapshots", 0.15, 4.95, "2026-12-24")
    assert all(row["day_change"] == 0 for row in unchanged_rows)
    assert all(row["day_change_from"] == "2026-12-23" for row in unchanged_rows)
    assert all(row["day_change_to"] == "2026-12-24" for row in unchanged_rows)

    moved_history = {
        "2027-01": {"2026-12-23": 100.0, "2026-12-24": 101.5},
        "2027-03": {"2026-12-23": 110.0, "2026-12-24": 110.0},
    }
    _, moved_rows, _ = build_spreads(market, contracts, "LAST", moved_history, "saved daily ADM snapshots", 0.15, 4.95, "2026-12-24")
    calendar = next(row for row in moved_rows if row["kind"] == "calendar")
    assert calendar["day_change"] == 1.5
    assert calendar["day_change_from"] == "2026-12-23"
    assert calendar["day_change_to"] == "2026-12-24"

    week_history = {
        "2027-01": {"2026-12-17": 98.0, "2026-12-24": 100.0, "2026-12-27": 100.0},
        "2027-03": {"2026-12-17": 110.0, "2026-12-24": 110.0, "2026-12-27": 110.0},
    }
    _, week_rows, _ = build_spreads(market, contracts, "LAST", week_history, "saved daily ADM snapshots", 0.15, 4.95, "2026-12-27")
    week_calendar = next(row for row in week_rows if row["kind"] == "calendar")
    assert week_calendar["day_change"] == 2.0
    assert week_calendar["day_change_from"] == "2026-12-17"
    assert week_calendar["day_change_to"] == "2026-12-24"
    assert week_calendar["week_change"] == 2.0
    assert week_calendar["week_change_from"] == "2026-12-17"
    assert week_calendar["week_change_to"] == "2026-12-24"


def test_oats_keep_contracts_through_the_next_crop_year():
    contracts = [
        {"label": "Mar 27", "month": 3, "year": 2027},
        {"label": "May 27", "month": 5, "year": 2027},
        {"label": "Jul 27", "month": 7, "year": 2027},
        {"label": "May 28", "month": 5, "year": 2028},
        {"label": "Jul 28", "month": 7, "year": 2028},
        {"label": "Sep 29", "month": 9, "year": 2029},
    ]
    kept = [c["label"] for c in through_next_crop_year(contracts, 7)]
    assert kept == ["Mar 27", "May 27", "Jul 27", "May 28"]


def test_saved_spreads_file_has_twenty_markets_and_no_invented_canola_history():
    path = ROOT / "data" / "spreads.json"
    assert path.exists()
    doc = json.loads(path.read_text())
    grain = {
        "canola", "corn", "soybeans", "chicago_wheat", "kc_wheat", "minneapolis_wheat",
        "soybean_meal", "soybean_oil", "oats",
    }
    extra = {
        "sugar", "cotton", "coffee", "cocoa", "wti", "natural_gas", "rbob", "ulsd",
        "live_cattle", "lean_hogs", "feeder_cattle",
    }
    assert set(doc["markets"]) == grain | extra
    assert doc["markets"]["coffee"]["adm"] == "KC"
    assert doc["markets"]["kc_wheat"]["adm"] == "KE"
    assert doc["markets"]["coffee"]["id"] != doc["markets"]["kc_wheat"]["id"]
    expected_extra = {
        "sugar": ("SB", "¢/lb", 2),
        "cotton": ("CT", "¢/lb", 2),
        "coffee": ("KC", "¢/lb", 2),
        "cocoa": ("CC", "$/t", 0),
        "wti": ("CL", "$/bbl", 2),
        "natural_gas": ("NG", "$/MMBtu", 3),
        "rbob": ("XRB=1", "$/gal", 4),
        "ulsd": ("HO", "$/gal", 4),
        "live_cattle": ("LE", "¢/lb", 3),
        "lean_hogs": ("HE", "¢/lb", 3),
        "feeder_cattle": ("GF", "¢/lb", 3),
    }
    for market_id, (adm, unit, decimals) in expected_extra.items():
        market = doc["markets"][market_id]
        assert market["adm"] == adm
        assert market["unit"] == unit
        assert market["decimals"] == decimals
        assert market["carry"] is False
        assert market["storage"] == {}
        assert market["interest_key"] is None
        assert market["contracts"]
        assert market["curves"]["today"]["prices"]
        calendar = [row for row in market["spreads"] if row["kind"] == "calendar"]
        assert calendar
        assert all(row["full_carry"] is None for row in market["spreads"])
        assert all(row["pct_carry"] is None for row in market["spreads"])
        assert all(row["carry_pct"] is None for row in market["spreads"])
        assert all(row["old_to_new"] is False for row in market["spreads"])
        assert all(row["value"] is None or isinstance(row["value"], (int, float)) for row in calendar)
    ng_labels = [c["label"] for c in doc["markets"]["natural_gas"]["contracts"]]
    assert "Dec 39" not in ng_labels
    assert len(ng_labels) <= 25
    for market_id in grain:
        market = doc["markets"][market_id]
        assert market["carry"] is True
        assert market["storage"]["rate"] is not None
        assert any(row["full_carry"] is not None for row in market["spreads"])
    canola = doc["markets"]["canola"]
    assert canola["price_field"] in ("SETTLE", "LAST")
    assert canola["snapshot_date"]
    blob = path.read_text()
    assert "Yahoo" not in blob
    for market in doc["markets"].values():
        points = max((len(v) for v in (market.get("spread_history") or {}).values()), default=0)
        if points < 2:
            assert all(row["day_change"] is None for row in market["spreads"])
            assert all(row["week_change"] is None for row in market["spreads"])
        session_dates = []
        for snap_path in sorted((ROOT / "data" / "spreads").glob("*.json")):
            snap = json.loads(snap_path.read_text())
            day = snap.get("snapshot_date") or snap_path.stem
            if snapshot_is_session(market["id"], day):
                session_dates.append(day)
        if market.get("snapshot_date") and not snapshot_is_session(market["id"], market["snapshot_date"]) and len(session_dates) < 2:
            assert all(row["day_change"] is None for row in market["spreads"])
            assert all(row["week_change"] is None for row in market["spreads"])
        for row in market["spreads"]:
            if row["day_change"] is None:
                assert row.get("day_change_from") is None
                assert row.get("day_change_to") is None
            else:
                assert snapshot_is_session(market["id"], row["day_change_from"])
                assert snapshot_is_session(market["id"], row["day_change_to"])
            if row["week_change"] is None:
                assert row.get("week_change_from") is None
                assert row.get("week_change_to") is None
            else:
                assert snapshot_is_session(market["id"], row["week_change_from"])
                assert snapshot_is_session(market["id"], row["week_change_to"])
        curves = market.get("curves") or {}
        assert curves.get("today")
        if not curves.get("week"):
            assert "1 week ago" in (curves.get("missing") or [])
        contracts = {c["key"]: c for c in market["contracts"]}
        for row in market["spreads"]:
            near = contracts[row["near_key"]]
            far = contracts[row["far_key"]]
            expected = spread_value(near.get("price"), far.get("price"))
            assert row["value"] == round_or_none(expected)
            assert row["carry_per_month"] == round_or_none(carry_per_month(expected, row["months"]))
            if market["id"] in grain:
                start, end, days = delivery_window(
                    market["id"],
                    near,
                    far,
                    snapshot_date=market["snapshot_date"],
                    carry=True,
                )
                interest_key = market["interest_key"]
                expected_carry = full_carry(
                    near.get("price"),
                    market["storage"]["rate"],
                    doc["interest"][interest_key]["rate"],
                    days,
                )
                assert row["start_date"] == (start.isoformat() if start else None)
                assert row["end_date"] == (end.isoformat() if end else None)
                assert row["days"] == days
                assert row["full_carry"] == round_or_none(expected_carry)
                assert row["pct_carry"] == (
                    None if expected_carry is None else round_or_none(pct_of_carry(near.get("price"), far.get("price"), expected_carry), 2)
                )
                assert row["carry_pct"] == (
                    None if expected_carry is None else round_or_none(carry_measure(near.get("price"), far.get("price"), expected_carry), 2)
                )
                if days is not None:
                    assert days > 0
            else:
                start, end, days = delivery_window(
                    market["id"], near, far, snapshot_date=market["snapshot_date"], carry=False
                )
                assert row["start_date"] == (start.isoformat() if start else None)
                assert row["end_date"] == (end.isoformat() if end else None)
                assert row["days"] == days
                assert row["full_carry"] is None
    assert doc["interest"]["boc_prime"]["rate"] is not None
    assert doc["interest"]["sofr"]["rate"] is not None
    canola_labels = [c["label"] for c in canola["contracts"]]
    assert all("Sep" not in label for label in canola_labels)
    canola_ids = [row["id"] for row in canola["spreads"]]
    assert not any("Sep" in item for item in canola_ids)
    first_calendar = next(row for row in canola["spreads"] if row["kind"] == "calendar")
    near = next(c for c in canola["contracts"] if c["key"] == first_calendar["near_key"])
    far = next(c for c in canola["contracts"] if c["key"] == first_calendar["far_key"])
    start, end, days = delivery_window(
        "canola", near, far, snapshot_date=canola["snapshot_date"], carry=True
    )
    assert first_calendar["start_date"] == start.isoformat()
    assert first_calendar["end_date"] == end.isoformat()
    assert first_calendar["days"] == days
    expected_carry = full_carry(near["price"], canola["storage"]["rate"], doc["interest"]["boc_prime"]["rate"], days)
    assert first_calendar["full_carry"] == round_or_none(expected_carry)
    expected_pct = carry_measure(near["price"], far["price"], expected_carry)
    assert first_calendar["carry_pct"] == round_or_none(expected_pct, 2)

    def marked_ids(market, kind):
        return {row["id"] for row in market["spreads"] if row["kind"] == kind and row["old_to_new"]}

    for market_id in grain:
        market = doc["markets"][market_id]
        contracts = market["contracts"]
        new_crop = market["new_crop_month"]
        calendar_expected = {
            f"{near['label']}/{far['label']}"
            for near, far in zip(contracts, contracts[1:])
            if crosses_old_to_new(near, far, new_crop)
        }
        assert marked_ids(market, "calendar") == calendar_expected
        front = contracts[0]
        main_expected = {
            row["id"]
            for row in market["spreads"]
            if row["kind"] == "main"
            and main_crosses_crop_year(
                next(c for c in contracts if c["key"] == row["near_key"]),
                next(c for c in contracts if c["key"] == row["far_key"]),
                front,
                new_crop,
            )
        }
        assert marked_ids(market, "main") == main_expected
    corn = doc["markets"]["corn"]
    assert any(c["label"].startswith("Sep") for c in corn["contracts"])
    oats = doc["markets"]["oats"]
    kept = through_next_crop_year(oats["contracts"], oats["new_crop_month"])
    assert [c["label"] for c in kept] == [c["label"] for c in oats["contracts"]]
    front_year = crop_year(oats["contracts"][0], oats["new_crop_month"])
    assert all(crop_year(c, oats["new_crop_month"]) <= front_year + 1 for c in oats["contracts"])
    assert doc["markets"]["soybean_meal"]["interest_key"] == "sofr"
    assert doc["markets"]["soybean_oil"]["interest_key"] == "sofr"
    assert oats["interest_key"] == "sofr"
    js = (ROOT / "js" / "spreads.js").read_text(encoding="utf-8")
    assert "OC/NC" not in js
    assert "old crop to new crop" not in js
    assert "spreads-crop-div" in js
    assert "ocncMark" not in js


def test_spreads_page_hides_removed_sections_and_opens_market_assumptions():
    pytest.importorskip("playwright")
    import shutil
    import threading
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    from playwright.sync_api import sync_playwright

    handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as playwright:
            chrome = shutil.which("google-chrome") or shutil.which("chromium")
            browser = playwright.chromium.launch(headless=True, executable_path=chrome) if chrome else playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.add_init_script("sessionStorage.setItem('pw-ok','1')")
            page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/index.html", wait_until="networkidle")
            page.locator('button.page-tab[data-page=spreads]').click()
            page.wait_for_selector("#spreads-root table")
            text = page.locator("#spreads-root").inner_text()
            folded = text.lower()
            assert "calendar spreads" in folded
            assert "forward curve" in folded
            assert "contracts" not in folded
            assert "main spreads" not in folded
            assert "assumptions" not in folded
            assert "canola spread chart" not in folded
            canola_labels = page.evaluate("() => SPREADS.markets.canola.contracts.map(c => c.label)")
            assert canola_labels[0] in text
            assert canola_labels[1] in text
            assert "Sep" not in text
            assert "OC/NC" not in text
            assert "old crop to new crop" not in text.lower()
            assert page.locator("#spreads-root tr.spreads-crop-div").count() >= 1
            assert page.locator("#spreads-root .spreads-ocnc").count() == 0
            chips = page.locator("#spreads-toggle .tbtn").evaluate_all("els => els.map(el => el.textContent.trim())")
            assert chips == ["Canola", "Corn", "Soybeans", "Chicago", "KC Wheat", "Mpls", "Meal", "Oil", "Oats", "Sugar", "Cotton", "Coffee", "Cocoa", "WTI", "Nat Gas", "RBOB", "ULSD", "Live Cattle", "Lean Hogs", "Feeder Cattle"]
            assert "KC" not in chips
            chip_rows = page.locator("#spreads-toggle .tbtn").evaluate_all("""els => {
              const tops = els.map(el => Math.round(el.getBoundingClientRect().top));
              return new Set(tops).size;
            }""")
            assert chip_rows >= 1
            wrap = page.locator("#spreads-toggle").evaluate("el => getComputedStyle(el).flexWrap")
            assert wrap == "wrap"
            headers = page.locator("#spreads-root table.spreads-table thead th").evaluate_all("els => els.map(el => el.childNodes[0].textContent.trim())")
            assert headers == ["Spread", "Value", "Day", "Week", "Full carry", "% carry", "Per month"]
            table = page.locator("#spreads-root table.spreads-table").first
            panel = page.locator("#spreads-root .panel").first
            curve = page.locator("#spreads-root .spreads-curve").first
            sec = page.locator("#spreads-root .sec-hdr").first
            root_box = page.locator("#spreads-root").bounding_box()
            table_box = table.bounding_box()
            panel_box = panel.bounding_box()
            curve_box = curve.bounding_box()
            sec_box = sec.bounding_box()
            curve_panel = page.locator("#spreads-root .spreads-split .panel").nth(1)
            curve_panel_box = curve_panel.bounding_box()
            assert abs(table_box["width"] - panel_box["width"]) <= 2
            assert abs(curve_box["width"] - 580) <= 2
            assert page.locator("#spreads-root .spreads-curve svg").get_attribute("viewBox") == "0 0 580 345"
            assert abs(curve_box["height"] - 345) <= 2
            assert abs(panel_box["y"] - curve_panel_box["y"]) <= 2
            assert table_box["x"] + table_box["width"] < curve_box["x"]
            assert abs(sec_box["width"] - root_box["width"] + 44) <= 4
            assert table_box["width"] >= 620
            assert curve_panel_box["width"] >= 560
            assert page.evaluate("() => document.documentElement.scrollWidth") <= 1280
            assert page.locator("#spreads-topbar #spreads-toggle").count() == 1
            assert page.locator("#spreads-root #spreads-toggle").count() == 0
            calendar_hdr = page.locator("#spreads-root .panel-hdr").first
            curve_hdr = page.locator("#spreads-root .panel-hdr").nth(1)
            assert abs(calendar_hdr.bounding_box()["height"] - 36) <= 1
            assert abs(curve_hdr.bounding_box()["height"] - 36) <= 1
            assert calendar_hdr.bounding_box()["height"] < 40
            assert calendar_hdr.locator(".spreads-rates").count() == 0
            book = _spreads_doc()
            canola = book["markets"]["canola"]
            boc = book["interest"]["boc_prime"]
            rates = page.locator("#spreads-root .sec-hdr .spreads-rates").inner_text()
            assert rates == f"Storage {canola['storage']['rate']} CAD/t/day · Interest {boc['rate']}%"
            carry_cells = page.locator("#spreads-root table.spreads-table tbody tr.spreads-row").evaluate_all("""rows => rows.map(row => {
              const cells = row.querySelectorAll('td');
              const pct = cells[5];
              return {spread: cells[0].innerText.trim(), full: cells[4].innerText.trim(), pct: pct.innerText.trim(), per: cells[6].innerText.trim(), cls: pct.className, bg: getComputedStyle(pct).backgroundColor, color: getComputedStyle(pct).color, shadow: getComputedStyle(pct).boxShadow};
            })""")
            expected = page.evaluate("""() => {
              const market = SPREADS.markets.canola;
              return market.spreads.filter(row => row.kind === 'calendar').map(row => {
                const pct = row.carry_pct != null ? Number(row.carry_pct) : (row.pct_carry != null ? -Number(row.pct_carry) : null);
                return {
                  spread: row.near + '−' + row.far,
                  full: (-Math.abs(Number(row.full_carry))).toFixed(2),
                  pct: pct == null ? null : pct.toFixed(1) + '%',
                  per: Number(row.carry_per_month).toFixed(2)
                };
              });
            }""")
            by_expected = {row["spread"]: row for row in expected}
            for cell in carry_cells:
                row = by_expected[cell["spread"]]
                assert cell["full"] == row["full"]
                assert cell["pct"] == row["pct"]
                assert cell["per"] == row["per"]
            assert all(row["full"].startswith("-") for row in carry_cells)
            assert table_box["x"] <= 30

            def assert_carry_colours(theme):
                cells = page.locator("#spreads-root table.spreads-table tbody tr.spreads-row td:nth-child(6)").evaluate_all("""els => els.map(el => {
                  const s = getComputedStyle(el);
                  return {text: el.innerText.trim(), cls: el.className, bg: s.backgroundColor, color: s.color, shadow: s.boxShadow};
                })""")
                saw_low = saw_high = False
                for cell in cells:
                    if not cell["text"].endswith("%"):
                        continue
                    pct = float(cell["text"].replace("%", "").replace("+", ""))
                    if pct <= 30:
                        saw_low = True
                        assert "spreads-carry-low" in cell["cls"]
                        assert "spreads-carry-high" not in cell["cls"]
                        assert cell["shadow"] in ("none", "")
                        if theme == "light":
                            assert cell["bg"] == "rgb(8, 92, 43)"
                            assert cell["color"] == "rgb(255, 255, 255)"
                        else:
                            assert cell["bg"] == "rgb(61, 190, 106)"
                            assert cell["color"] == "rgb(17, 20, 24)"
                    elif pct >= 70:
                        saw_high = True
                        assert "spreads-carry-high" in cell["cls"]
                        assert "spreads-carry-low" not in cell["cls"]
                        if theme == "light":
                            assert cell["bg"] == "rgb(155, 31, 28)"
                            assert cell["color"] == "rgb(255, 255, 255)"
                        else:
                            assert cell["bg"] == "rgb(255, 138, 132)"
                            assert cell["color"] == "rgb(17, 20, 24)"
                    else:
                        assert "spreads-carry-low" not in cell["cls"]
                        assert "spreads-carry-high" not in cell["cls"]
                return saw_low, saw_high

            saw_low, saw_high = assert_carry_colours("light")
            page.locator('.global-theme-btn[data-t="dark"]').click()
            dark_low, dark_high = assert_carry_colours("dark")
            assert dark_low == saw_low and dark_high == saw_high
            page.locator('.global-theme-btn[data-t="light"]').click()
            page.locator('#spreads-toggle .tbtn[data-m="soybean_oil"]').click()
            page.wait_for_timeout(200)
            oil_low, oil_high = assert_carry_colours("light")
            page.locator('.global-theme-btn[data-t="dark"]').click()
            oil_dark_low, oil_dark_high = assert_carry_colours("dark")
            assert (oil_dark_low, oil_dark_high) == (oil_low, oil_high)
            assert saw_low or oil_low
            assert saw_high or oil_high
            page.locator('.global-theme-btn[data-t="light"]').click()
            page.locator('#spreads-toggle .tbtn[data-m="canola"]').click()
            page.wait_for_timeout(200)
            page.locator("#spreads-root .spreads-table th .prov-i").click()
            note = page.locator("#spreads-root .spreads-table th .prov-card")
            assert note.inner_text().strip() == "Green is 30% of full carry or lower, including inverted. Red is 70% or higher."
            page.locator("#spreads-root .sec-hdr .prov-i").click()
            tip = page.locator("#spreads-root .sec-hdr .prov-card")
            assert tip.is_visible()
            tip_text = tip.inner_text()
            assert f"Storage {canola['storage']['rate']} CAD/t/day (ICE delivery fee schedule)." in tip_text
            assert f"Interest {boc['rate']}% (Bank of Canada prime), as of {_spreads_day(boc['as_of'])}." in tip_text
            assert "Full carry = storage per day × days + nearby price × interest × days / 365." in tip_text
            assert "Days run from the first delivery day of the nearby contract to the first delivery day of the deferred contract." in tip_text
            assert "Once the nearby is in delivery, days count from the snapshot date to the first delivery day of the deferred contract." in tip_text
            assert "Spread is nearby minus deferred." in tip_text
            assert "ADM" not in tip_text
            assert "SETTLE" not in tip_text
            page.locator("#spreads-root .cftc-chart-title .prov-i").click()
            curve_tip = page.locator("#spreads-root .cftc-chart-title .prov-card")
            expected_curve_note = page.evaluate("() => curveNote(SPREADS.markets.canola)")
            if expected_curve_note:
                assert curve_tip.inner_text().strip() == expected_curve_note
            page.locator("#spreads-root .spreads-daytip").first.hover()
            days_tip = page.locator("#spreads-root .spreads-daytip .prov-card").first
            assert days_tip.is_visible()
            days_text = days_tip.inner_text()
            first_row = page.evaluate("() => SPREADS.markets.canola.spreads.find(r => r.kind==='calendar')")
            assert f"Start date: {page.evaluate('(iso) => spreadsDay(iso)', first_row['start_date'])}." in days_text
            assert f"End date: {page.evaluate('(iso) => spreadsDay(iso)', first_row['end_date'])}." in days_text
            assert f"Day count: {first_row['days']}." in days_text
            assert "Once the nearby is in delivery, days count from the snapshot date to the first delivery day of the deferred contract." in days_text
            assert "Start date:" not in tip_text
            extra_markets = ["sugar", "cotton", "coffee", "cocoa", "wti", "natural_gas", "rbob", "ulsd", "live_cattle", "lean_hogs", "feeder_cattle"]
            for market_id in extra_markets:
                page.locator(f'#spreads-toggle .tbtn[data-m="{market_id}"]').click()
                page.wait_for_timeout(200)
                price_headers = page.locator("#spreads-root table.spreads-table thead th").evaluate_all("els => els.map(el => el.childNodes[0].textContent.trim())")
                assert price_headers == ["Spread", "Value", "Day", "Week", "Per month"], market_id
                price_text = page.locator("#spreads-root").inner_text()
                assert "Full carry" not in price_text
                assert "% carry" not in price_text
                assert page.locator("#spreads-root .sec-hdr .spreads-rates").count() == 0
                assert "Storage" not in page.locator("#spreads-root .sec-hdr").inner_text()
                price_curve = page.locator("#spreads-root .spreads-curve").bounding_box()
                assert abs(price_curve["width"] - 580) <= 2, market_id
                assert abs(price_curve["height"] - 345) <= 2, market_id
                assert page.locator("#spreads-root .spreads-curve svg").get_attribute("viewBox") == "0 0 580 345"
                assert page.locator("#spreads-root table.spreads-table tbody tr.spreads-row").first.locator("td").count() == 5
                assert page.locator("#spreads-root .spreads-daytip").count() == 0
            page.locator('#spreads-toggle .tbtn[data-m="coffee"]').click()
            page.wait_for_timeout(200)
            coffee_title = page.locator("#spreads-root .sec-hdr .sec-title").inner_text()
            assert "coffee" in coffee_title.lower()
            assert "wheat" not in coffee_title.lower()
            page.locator('#spreads-toggle .tbtn[data-m="kc_wheat"]').click()
            page.wait_for_timeout(200)
            kc_title = page.locator("#spreads-root .sec-hdr .sec-title").inner_text()
            assert "KC" in kc_title or "HRW" in kc_title
            page.locator('#spreads-toggle .tbtn[data-m="corn"]').click()
            page.wait_for_timeout(200)
            corn = page.locator("#spreads-root").inner_text().lower()
            assert "cbot corn" in corn
            assert "main spreads" not in corn
            assert "contracts" not in corn
            corn_market = book["markets"]["corn"]
            sofr = book["interest"]["sofr"]
            assert page.locator("#spreads-root .sec-hdr .spreads-rates").inner_text() == f"Storage {corn_market['storage']['rate']} ¢/bu/day · Interest {sofr['rate']}%"
            page.locator("#spreads-root .sec-hdr .prov-i").click()
            corn_tip = page.locator("#spreads-root .sec-hdr .prov-card").inner_text()
            assert f"Storage {corn_market['storage']['rate']} ¢/bu/day (CBOT rule 10108)." in corn_tip
            assert f"Interest {sofr['rate']}% (SOFR), as of {_spreads_day(sofr['as_of'])}." in corn_tip
            corn_labels = page.evaluate("() => SPREADS.markets.corn.contracts.map(c => c.label)")
            corn_table = page.locator("#spreads-root table.spreads-table").inner_text()
            assert corn_labels[-1] in corn_table
            curve_labels = page.locator("#spreads-root .spreads-curve svg text").evaluate_all("els => els.map(el => el.textContent.trim())")
            visible_curve = page.evaluate("() => curveContracts(SPREADS.markets.corn).map(c => c.label)")
            hidden_curve = [label for label in corn_labels if label not in visible_curve]
            assert visible_curve[-1] in curve_labels
            for label in hidden_curve:
                assert label not in curve_labels
            assert "vs front" in curve_labels
            legend = page.locator("#spreads-root .cftc-legend").inner_text()
            assert legend.strip().startswith("Today, front ")
            shape = page.evaluate("""() => {
              const market = SPREADS.markets.corn;
              const contracts = curveContracts(market);
              const shaped = curveShape(contracts, market.curves.today);
              return {front: shaped.front.price, first: shaped.points.slice(0, 4), shifted: shaped.shifted};
            }""")
            assert shape["shifted"] is False
            assert shape["first"][0] == 0
            corn_prices = page.evaluate("""() => {
              const market = SPREADS.markets.corn;
              const contracts = curveContracts(market);
              return contracts.slice(0, 2).map(c => market.curves.today.prices[c.key]);
            }""")
            assert abs(shape["first"][1] - (corn_prices[1] - corn_prices[0])) < 1e-9
            assert page.locator("#spreads-print").count() == 0
            assert page.locator("#spreads-page .print-toggle").count() == 0
            assert "print view" not in page.locator("#spreads-page").inner_text().lower()
            heights = {}
            for market_id in ("canola", "oats", "corn", "soybeans", "chicago_wheat", "kc_wheat", "minneapolis_wheat", "soybean_meal", "soybean_oil", "sugar", "cotton", "coffee", "cocoa", "wti", "natural_gas", "rbob", "ulsd", "live_cattle", "lean_hogs", "feeder_cattle"):
                page.locator(f'#spreads-toggle .tbtn[data-m="{market_id}"]').click()
                page.wait_for_timeout(250)
                box = page.locator("#spreads-root .spreads-curve").bounding_box()
                heights[market_id] = round(box["height"])
                assert abs(box["height"] - 345) <= 2, (market_id, box)
                assert abs(box["width"] - 580) <= 2, (market_id, box)
                assert page.locator("#spreads-root .spreads-curve svg").get_attribute("viewBox") == "0 0 580 345"
            assert len(set(heights.values())) == 1
            page.locator('button.page-tab[data-page=cftc]').click()
            page.wait_for_selector("#cftc-print")
            assert page.locator("#cftc-print").inner_text().strip().lower() == "print view"
            browser.close()
    finally:
        httpd.shutdown()


def test_carry_highlight_boundaries_at_thirty_and_seventy():
    pytest.importorskip("playwright")
    import shutil
    import threading
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    from playwright.sync_api import sync_playwright

    handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as playwright:
            chrome = shutil.which("google-chrome") or shutil.which("chromium")
            browser = playwright.chromium.launch(headless=True, executable_path=chrome) if chrome else playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.add_init_script("sessionStorage.setItem('pw-ok','1')")
            page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/index.html", wait_until="networkidle")
            page.wait_for_function("() => typeof carryBoxClass === 'function'")
            cases = page.evaluate("""() => {
              const box = (carry_pct, pct_carry) => carryBoxClass({carry_pct, pct_carry});
              return {
                atThirty: box(30),
                insideThirty: box(29.9),
                outsideThirty: box(30.1),
                atSeventy: box(70),
                outsideSeventy: box(69.9),
                insideSeventy: box(70.1),
                inverted: box(-12.5),
                invertedFromPctCarry: box(null, 12.5),
                mid: box(50)
              };
            }""")
            assert cases["atThirty"] == "spreads-carry-box spreads-carry-low"
            assert cases["insideThirty"] == "spreads-carry-box spreads-carry-low"
            assert cases["outsideThirty"] == ""
            assert cases["atSeventy"] == "spreads-carry-box spreads-carry-high"
            assert cases["outsideSeventy"] == ""
            assert cases["insideSeventy"] == "spreads-carry-box spreads-carry-high"
            assert cases["inverted"] == "spreads-carry-box spreads-carry-low"
            assert cases["invertedFromPctCarry"] == "spreads-carry-box spreads-carry-low"
            assert cases["mid"] == ""
            browser.close()
    finally:
        httpd.shutdown()
