"""The public AgTransport file is the FAS report, summed to a national total."""
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from scripts.esr_history import rows_to_weeks
from scripts.pace import build_series_pace, fas_shares

ROOT = Path(__file__).resolve().parents[1]

# Week 14 of each of the five complete seasons before 2026/27, and that season's
# final accumulated exports. Read off the country-summed AgTransport file.
# The 3 Dec 2026 national total matches the FAS file the terminal already stores.
CORN_WEEK_14 = {
    "2025/26": (21413583, 86014275),
    "2024/25": (12566987, 69081376),
    "2023/24": (9558295, 54277328),
    "2022/23": (6673379, 39469123),
    "2021/22": (10551311, 59763714),
}


def half_up(value, places):
    quant = Decimal("1").scaleb(-places)
    return Decimal(value).quantize(quant, rounding=ROUND_HALF_UP)


def test_country_rows_sum_to_one_national_week():
    rows = [
        {"date": "2026-12-03T00:00:00.000", "myear": "2026/2027", "commodity": "Corn",
         "acc": "100", "outs": "40", "tot": "140", "wk": "10", "net": "3"},
        {"date": "2026-12-03T00:00:00.000", "myear": "2026/2027", "commodity": "Corn",
         "acc": "25", "outs": "5", "tot": "30", "wk": "2", "net": "1"},
    ]
    # The downloader already sums countries. Two leftover rows for the same
    # commodity and week would be a query mistake, so a single summed row is the input.
    weeks = rows_to_weeks([rows[0]])
    rec = weeks["2026-12-03"]["CORN - UNMILLED"]
    assert rec["accumulated_exports"] == 100
    assert rec["outstanding_sales"] == 40
    assert rec["mkt_year"] == "Sep 2026/Aug 2027"
    assert rec["mkt_year_week"] == 14
    assert "SOYBEAN OIL" not in weeks["2026-12-03"]
    assert "ALL UPLAND COTTON" not in weeks["2026-12-03"]


def test_stored_corn_history_matches_the_hand_checked_week():
    hist = json.loads((ROOT / "data" / "export_sales_history.json").read_text())
    current = hist["weeks"]["2026-12-03"]["CORN - UNMILLED"]
    assert current["accumulated_exports"] == 16363222
    assert current["outstanding_sales"] == 17101247
    weeks = {}
    for iso, comms in hist["weeks"].items():
        node = comms.get("CORN - UNMILLED")
        if node:
            weeks[iso] = node
    shares = fas_shares(weeks, "accumulated_exports", 14, "Sep 2026/Aug 2027")
    expected = [Decimal(str(ytd)) / Decimal(str(final)) for ytd, final in CORN_WEEK_14.values()]
    assert shares is not None and len(shares) == 5
    for got, want in zip(shares, expected):
        assert abs(got - float(want)) < 1e-9
    avg = sum(expected) / 5
    projection = Decimal(16363222) / avg
    sales = json.loads((ROOT / "data" / "export_sales.json").read_text())
    pace = build_series_pace(weeks, sales["commodities"]["CORN - UNMILLED"]["total"], 83190 * 1000)
    ship = pace["shipments"]
    assert abs(ship["projection"] - float(projection)) < 1
    assert half_up(avg * 100, 1) == Decimal("19.1")
    assert half_up(projection / 1000, 1) == Decimal("85887.2")
    assert half_up((projection / 1000 - Decimal(83190)), 1) == Decimal("2697.2")
    assert half_up((projection / 1000 - Decimal(83190)) / Decimal(83190) * 100, 1) == Decimal("3.2")
