"""Hogs and Pigs figures stay the ones NASS printed."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from scripts.fetch_hogs import parse_hogs

ROOT = Path(__file__).resolve().parents[1]

SEPTEMBER = """
Released September 24, 2026, by the National Agricultural Statistics Service
Hogs and Pigs Inventory by Class, Weight Group, and Quarter - United States:
2025 and 2026
[May not add due to rounding. Blank data cells indicate estimation period has not
yet begun]
----------------------------------------------------------------------------------
                                        :             :             :   2026 as
                  Item                  :    2025     :    2026     :   percent
                                        :             :             :   of 2025
----------------------------------------------------------------------------------
March 1 inventory                       :
  All hogs and pigs.....................:   73,997        73,571           99
    Kept for breeding...................:    5,980         5,892           99
    Market..............................:   68,017        67,679          100
  Market hogs and pigs by weight groups :
    Under 50 pounds.....................:   20,811        20,316           98
    50-119 pounds.......................:   18,772        18,843          100
    120-179 pounds......................:   15,865        15,933          100
    180 pounds and over.................:   12,569        12,587          100
September 1 inventory                   :
  All hogs and pigs.....................:   75,438        74,302           98
    Kept for breeding...................:    5,936         5,875           99
    Market..............................:   69,502        68,427           98
  Market hogs and pigs by weight groups :
    Under 50 pounds.....................:   22,211        21,866           98
    50-119 pounds.......................:   20,283        19,976           98
    120-179 pounds......................:   14,358        14,142           98
    180 pounds and over.................:   12,650        12,443           98
December 1 inventory                    :
  All hogs and pigs.....................:   75,205
    Kept for breeding...................:    5,903
    Market..............................:   69,302
"""


def test_september_inventory_uses_the_printed_percent():
    row = parse_hogs(SEPTEMBER)
    latest = row["quarters"]["2026-09-01"]
    assert latest["all_hogs"]["current"] == 74302
    assert latest["all_hogs"]["year_ago"] == 75438
    # 74302/75438 is 98.5, which the report prints as 98.
    assert latest["all_hogs"]["pct_of_year_ago"] == 98
    assert latest["market"]["pct_of_year_ago"] == 98
    assert "2026-12-01" not in row["quarters"]
    assert row["released"] == "September 24, 2026"


def test_hogs_file_covers_every_quarter_from_2021():
    book = json.loads((ROOT / "data" / "hogs.json").read_text())
    rows = {row["as_of"]: row for row in book["inventory"]}
    year, month = 2021, 3
    latest = max(rows)
    missing = []
    while f"{year:04d}-{month:02d}-01" <= latest:
        key = f"{year:04d}-{month:02d}-01"
        if key not in rows:
            missing.append(key)
        else:
            row = rows[key]["rows"]["all_hogs"]
            assert row["current"] > 0
            assert isinstance(row["pct_of_year_ago"], int)
        month += 3
        if month > 12:
            month = 3
            year += 1
    assert missing == []
    last = rows[latest]
    released = datetime.strptime(last["released"], "%B %d, %Y").date()
    assert last["rows"]["all_hogs"]["current"] > 0
    assert isinstance(last["rows"]["all_hogs"]["pct_of_year_ago"], int)
    # The December 23, 2026 report revised September 1. The September 24 print
    # of 74,302 is superseded; the stored history keeps the latest printed revision.
    september = rows["2026-09-01"]["rows"]["all_hogs"]
    assert september["current"] == 75482
    assert september["year_ago"] == 75578
    assert september["pct_of_year_ago"] == 100
    assert released >= datetime.strptime("December 23, 2026", "%B %d, %Y").date()
    assert book["latest"]["as_of"] == "2026-12-01"
    assert book["latest"]["released"] == "December 23, 2026"
    december = rows["2026-12-01"]["rows"]["all_hogs"]
    assert december["current"] == 75797
    assert december["year_ago"] == 75345
    assert december["pct_of_year_ago"] == 101
    page = (ROOT / "js" / "cattle.js").read_text(encoding="utf-8")
    assert "data/hogs.json" in page
    assert "Peak" not in page
