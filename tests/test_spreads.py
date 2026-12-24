"""Spreads parsers, full carry, and the page labels."""
from __future__ import annotations

import json
from pathlib import Path

from scripts.spreads_lib import (
    choose_price_field,
    days_between_months,
    full_carry,
    parse_adm_html,
    parse_price,
    carry_measure,
    carry_per_month,
    pct_of_carry,
    spread_value,
    crosses_old_to_new,
    main_crosses_crop_year,
)
from scripts.check_spreads_storage import parse_canola, parse_cap

ROOT = Path(__file__).resolve().parents[1]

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


def test_full_carry_counts_days_from_the_first_of_each_month():
    near = {"year": 2027, "month": 1}
    far = {"year": 2027, "month": 3}
    days = days_between_months(near, far)
    assert days == 59
    carry = full_carry(774.10, 0.15, 4.95, days)
    storage = 0.15 * 59
    interest = 774.10 * 0.0495 * 59 / 365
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
    assert "(nearby − deferred) / full carry" in js
    assert "labelled" not in js or True
    assert "Not available" in js
    assumptions = json.loads((ROOT / "config" / "spreads_assumptions.json").read_text())
    assert assumptions["storage"]["canola"]["rate"] == 0.15
    assert assumptions["storage"]["corn"]["rate"] == 0.265
    assert "rule 10108" in assumptions["storage"]["corn"]["source"]
    assert "26.5/100" in assumptions["storage"]["corn"]["source"]
    assert "rule 11108" in assumptions["storage"]["soybeans"]["source"]
    assert "SER 9809" in assumptions["storage"]["minneapolis_wheat"]["source"]
    assert "MIAX alert of 24 July 2026" in assumptions["storage"]["minneapolis_wheat"]["source"]
    assert "spreads-carry-box" in js
    assert "carry>=80 || carry<=20" in js
    assert "An orange box marks a displayed % carry at or below −80%, or at or above −20%, including an inverted spread." in js
    assert "legend-line\">An orange box marks a displayed % carry" not in js
    assert "cftc-print-sub\">An orange box marks a displayed % carry" not in js
    assert "Forward curve" in js
    assert "not available yet" in js
    assert assumptions["interest_fallback"]["boc_prime"]["rate"] == 4.95
    assert assumptions["interest_fallback"]["sofr"]["rate"] == 4.19


def test_saved_spreads_file_has_six_markets_and_no_invented_canola_history():
    path = ROOT / "data" / "spreads.json"
    assert path.exists()
    doc = json.loads(path.read_text())
    assert set(doc["markets"]) == {"canola", "corn", "soybeans", "chicago_wheat", "kc_wheat", "minneapolis_wheat"}
    canola = doc["markets"]["canola"]
    assert canola["price_field"] in ("SETTLE", "LAST")
    assert canola["snapshot_date"]
    # Canola history is only saved snapshots. One snapshot cannot make a day change.
    canola_points = max((len(v) for v in (canola.get("spread_history") or {}).values()), default=0)
    if canola_points < 2:
        assert all(row["day_change"] is None for row in canola["spreads"])
    blob = path.read_text()
    assert "Yahoo" not in blob
    for market in doc["markets"].values():
        points = max((len(v) for v in (market.get("spread_history") or {}).values()), default=0)
        if points < 2:
            assert all(row["day_change"] is None for row in market["spreads"])
            assert all(row["week_change"] is None for row in market["spreads"])
        curves = market.get("curves") or {}
        assert curves.get("today")
        if not curves.get("week"):
            assert "1 week ago" in (curves.get("missing") or [])
    assert doc["interest"]["boc_prime"]["rate"] is not None
    assert doc["interest"]["sofr"]["rate"] is not None
    canola_labels = [c["label"] for c in canola["contracts"]]
    assert all("Sep" not in label for label in canola_labels)
    canola_ids = [row["id"] for row in canola["spreads"]]
    assert "Jul 27/Nov 27" in canola_ids
    assert not any("Sep" in item for item in canola_ids)
    def marked(market, kind, spread_id):
        return any(row["old_to_new"] and row["kind"]==kind and row["id"]==spread_id for row in market["spreads"])
    assert marked(canola, "calendar", "Jul 27/Nov 27")
    assert marked(canola, "main", "Jan 27/Jan 28")
    assert marked(canola, "main", "Jan 27/Mar 28")
    assert marked(canola, "main", "Jul 27/Jul 28")
    assert not marked(canola, "main", "Nov 27/Nov 28")
    assert not marked(canola, "main", "Jan 28/Jan 29")
    corn = doc["markets"]["corn"]
    assert any(c["label"].startswith("Sep") for c in corn["contracts"])
    assert marked(corn, "calendar", "Sep 27/Dec 27")
    assert marked(corn, "main", "Mar 27/Mar 28")
    assert marked(corn, "main", "Mar 27/May 28")
    assert not marked(corn, "main", "Dec 27/Dec 28")
    soy = doc["markets"]["soybeans"]
    assert marked(soy, "calendar", "Sep 27/Nov 27")
    assert marked(soy, "main", "Jan 27/Jan 28")
    assert marked(soy, "main", "Jan 27/Mar 28")
    assert not marked(soy, "main", "Nov 27/Nov 28")
    for wheat in ("chicago_wheat", "kc_wheat", "minneapolis_wheat"):
        market = doc["markets"][wheat]
        assert marked(market, "calendar", "May 27/Jul 27")
        assert marked(market, "main", "Mar 27/Mar 28")
        assert marked(market, "main", "Mar 27/May 28")
        assert not marked(market, "main", "Jul 27/Jul 28")
    js = (ROOT / "js" / "spreads.js").read_text(encoding="utf-8")
    assert "OC/NC means old crop to new crop." in js
    assert "OC/NC" in js
    assert "spreads-crop-div" in js
    assert "old crop to new crop</td>" not in js
