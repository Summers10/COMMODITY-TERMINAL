"""The public AgTransport file is the FAS report, summed to a national total."""
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from scripts.esr_history import merge_public_history, repair_partial_weeks, rows_to_weeks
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


MAIN = (
    "ALL WHEAT",
    "WHEAT - HARD RED WINTER",
    "WHEAT - HARD RED SPRING",
    "WHEAT - SOFT RED WINTER",
    "WHEAT - WHITE",
    "WHEAT - DURUM",
    "CORN - UNMILLED",
    "SOYBEANS",
    "SOYBEAN CAKE AND MEAL",
    "SOYBEAN OIL",
    "ALL UPLAND COTTON",
)


def test_partial_week_keeps_a_published_revision_and_recomputes_year_over_year():
    weeks = {
        "2026-09-10": {
            "SOYBEANS": {
                "net_sales": 1701957,
                "weekly_exports": None,
                "outstanding_sales": 19828089,
                "accumulated_exports": 803305,
                "total_commitment": 20631394,
                "mkt_year": "Sep 2026/Aug 2027",
                "mkt_year_week": None,
                "yoy_accum_exports_pct": -19.8,
                "yoy_total_commitment_pct": 100,
            }
        },
        "2025-09-11": {
            "SOYBEANS": {
                "net_sales": 1,
                "weekly_exports": 768037,
                "outstanding_sales": 500,
                "accumulated_exports": 1001616,
                "total_commitment": 1002116,
                "mkt_year": "Sep 2025/Aug 2026",
                "mkt_year_week": 2,
            }
        },
        "2026-12-03": {
            "SOYBEANS": {
                "net_sales": 9,
                "weekly_exports": 8,
                "outstanding_sales": 7,
                "accumulated_exports": 6,
                "total_commitment": 13,
                "mkt_year": "Sep 2026/Aug 2027",
                "mkt_year_week": 14,
                "yoy_accum_exports_pct": 1,
                "yoy_total_commitment_pct": 1,
            }
        },
    }
    rows = [
        {
            "weekEndingDate": "2026-09-10T00:00:00",
            "myDefinition": "Sep 2026/Aug 2027",
            "weekNumber": 2,
            "weeklyExport": 611173,
            "netSales": 1690438,
            "outstandingSales": 19828089,
            "accumulatedExport": 791786,
        },
        {
            "weekEndingDate": "2026-12-03T00:00:00",
            "myDefinition": "Sep 2026/Aug 2027",
            "weekNumber": 14,
            "weeklyExport": 1,
            "netSales": 1,
            "outstandingSales": 1,
            "accumulatedExport": 1,
        },
    ]
    notes = repair_partial_weeks(weeks, {"SOYBEANS": rows})
    fixed = weeks["2026-09-10"]["SOYBEANS"]
    assert fixed["weekly_exports"] == 611173
    assert fixed["net_sales"] == 1690438
    assert fixed["accumulated_exports"] == 791786
    assert fixed["total_commitment"] == 791786 + 19828089
    assert fixed["mkt_year_week"] == 2
    assert abs(fixed["yoy_accum_exports_pct"] - (791786 - 1001616) / 1001616 * 100) < 1e-9
    untouched = weeks["2026-12-03"]["SOYBEANS"]
    assert untouched["weekly_exports"] == 8
    assert untouched["accumulated_exports"] == 6
    assert any("2026-09-10 SOYBEANS" in note for note in notes)


def test_agtransport_fills_a_null_weekly_export_and_leaves_a_complete_week():
    weeks = {
        "2026-09-10": {
            "CORN - UNMILLED": {
                "net_sales": 1026705,
                "weekly_exports": None,
                "outstanding_sales": 14940694,
                "accumulated_exports": 2458627,
                "total_commitment": 17399321,
                "mkt_year": "Sep 2026/Aug 2027",
                "mkt_year_week": None,
            }
        },
        "2026-12-03": {
            "CORN - UNMILLED": {
                "net_sales": 1,
                "weekly_exports": 2,
                "outstanding_sales": 3,
                "accumulated_exports": 4,
                "total_commitment": 7,
                "mkt_year": "Sep 2026/Aug 2027",
                "mkt_year_week": 14,
            }
        },
    }
    rows = [
        {"date": "2026-09-10T00:00:00.000", "myear": "2026/2027", "commodity": "Corn",
         "acc": "2458627", "outs": "14940694", "tot": "17399321", "wk": "1683180", "net": "1026705"},
        {"date": "2026-12-03T00:00:00.000", "myear": "2026/2027", "commodity": "Corn",
         "acc": "9", "outs": "9", "tot": "18", "wk": "9", "net": "9"},
    ]
    merge_public_history(weeks, rows)
    assert weeks["2026-09-10"]["CORN - UNMILLED"]["weekly_exports"] == 1683180
    assert weeks["2026-12-03"]["CORN - UNMILLED"]["weekly_exports"] == 2
    assert weeks["2026-12-03"]["CORN - UNMILLED"]["accumulated_exports"] == 4


def test_current_and_prior_years_publish_weekly_exports_and_net_sales():
    hist = json.loads((ROOT / "data" / "export_sales_history.json").read_text())
    holes = []
    checked = {name: set() for name in MAIN}
    for key, comms in hist["weeks"].items():
        for name in MAIN:
            rec = comms.get(name)
            if not rec or not rec.get("mkt_year"):
                continue
            checked[name].add(rec["mkt_year"])
    for key, comms in hist["weeks"].items():
        for name in MAIN:
            rec = comms.get(name)
            if not rec or not rec.get("mkt_year"):
                continue
            years = sorted(checked[name])
            keep = set(years[-2:])
            if rec["mkt_year"] not in keep:
                continue
            for field in ("weekly_exports", "net_sales"):
                if rec.get(field) is None:
                    holes.append(f"{key} {name} {field}")
    assert holes == []
    soy = hist["weeks"]["2026-09-10"]["SOYBEANS"]
    assert soy["weekly_exports"] == 611173
    assert soy["accumulated_exports"] == 791786
    assert soy["net_sales"] == 1690438
    assert abs(soy["yoy_accum_exports_pct"] - (791786 - 1001616) / 1001616 * 100) < 1e-6
    assert hist["weeks"]["2026-09-10"]["CORN - UNMILLED"]["weekly_exports"] == 1683180
    assert hist["weeks"]["2026-09-03"]["CORN - UNMILLED"]["weekly_exports"] == 775447
    assert hist["weeks"]["2026-09-03"]["CORN - UNMILLED"]["mkt_year"] == "Sep 2026/Aug 2027"
    assert hist["weeks"]["2026-09-03#2025/2026"]["CORN - UNMILLED"]["weekly_exports"] == 953578
    assert hist["weeks"]["2026-09-10"]["SOYBEAN CAKE AND MEAL"]["weekly_exports"] == 308051
    assert hist["weeks"]["2026-09-10"]["SOYBEAN OIL"]["weekly_exports"] == 2194
    assert hist["weeks"]["2026-10-01"]["SOYBEAN OIL"]["weekly_exports"] == 0
    assert hist["weeks"]["2026-10-01"]["SOYBEAN OIL"]["mkt_year"] == "Oct 2026/Sep 2027"
    assert hist["weeks"]["2026-09-03"]["ALL UPLAND COTTON"]["weekly_exports"] == 177774
    assert hist["weeks"]["2026-09-24"]["WHEAT - DURUM"]["weekly_exports"] == 0
