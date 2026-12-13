"""National weekly FAS export sales from the public AgTransport file.

USDA AMS republishes the FAS Export Sales report at
https://agtransport.usda.gov/Exports/Export-Sales/wnn7-29tu
with no API key. Country rows sum to the national total the terminal
already shows. The file covers wheat, corn, and soybeans only.
Soymeal, soyoil, and cotton are not in it. The FAS Open Data API that
does carry them requires a key.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from collections import defaultdict

try:
    from scripts.pace import esr_week
except ImportError:
    from pace import esr_week

SOURCE = "https://agtransport.usda.gov/resource/wnn7-29tu.json"
PAGE = "https://agtransport.usda.gov/Exports/Export-Sales/wnn7-29tu"

# First June that still leaves five complete wheat, corn, and soybean years
# before the 2026/27 season, plus the current season.
START = "2020-06-01T00:00:00.000"

CLASS_NAME = {
    "HRW": "WHEAT - HARD RED WINTER",
    "HRS": "WHEAT - HARD RED SPRING",
    "SRW": "WHEAT - SOFT RED WINTER",
    "White": "WHEAT - WHITE",
    "Durum": "WHEAT - DURUM",
}
SEASON = {
    "Corn": ("Sep", "Aug"),
    "Soybeans": ("Sep", "Aug"),
    "Wheat": ("Jun", "May"),
}
SINGLE = {
    "Corn": "CORN - UNMILLED",
    "Soybeans": "SOYBEANS",
}


def marketing_label(commodity, myear):
    start, end = SEASON[commodity]
    a, b = str(myear).split("/")
    return f"{start} {a}/{end} {b}"


def _num(value):
    if value is None or value == "":
        return None
    return float(value)


def _record(row, label, week):
    acc = _num(row.get("acc"))
    outs = _num(row.get("outs"))
    tot = _num(row.get("tot"))
    if tot is None and acc is not None and outs is not None:
        tot = acc + outs
    return {
        "net_sales": _num(row.get("net")),
        "weekly_exports": _num(row.get("wk")),
        "outstanding_sales": outs,
        "accumulated_exports": acc,
        "total_commitment": tot,
        "mkt_year": label,
        "mkt_year_week": week,
    }


def _add(bucket, row):
    for key in ("acc", "outs", "tot", "wk", "net"):
        n = _num(row.get(key))
        if n is None:
            continue
        bucket[key] = (bucket.get(key) or 0) + n


def rows_to_weeks(rows):
    """Country-summed rows to the history shape, one national total per week."""
    grouped = defaultdict(list)
    for row in rows:
        commodity = row.get("commodity")
        if commodity not in SEASON or not row.get("date") or not row.get("myear"):
            continue
        iso = str(row["date"])[:10]
        grouped[(iso, commodity, row["myear"])].append(row)

    by_date = defaultdict(list)
    for (iso, commodity, myear), parts in grouped.items():
        by_date[(iso, commodity)].append((myear, parts))

    weeks = {}
    for (iso, commodity), years in by_date.items():
        multi = len(years) > 1
        wheat_parts = []
        for myear, parts in years:
            label = marketing_label(commodity, myear)
            week = esr_week(iso, label)
            key = f"{iso}#{myear}" if multi else iso
            slot = weeks.setdefault(key, {})
            if commodity in SINGLE and len(parts) == 1 and not parts[0].get("type"):
                slot[SINGLE[commodity]] = _record(parts[0], label, week)
            if commodity == "Wheat":
                wheat_parts.append((myear, parts, label, week, key))
        if commodity == "Wheat":
            for myear, parts, label, week, key in wheat_parts:
                classes = {}
                total = {}
                for part in parts:
                    name = CLASS_NAME.get(part.get("type"))
                    if name:
                        classes[name] = _record(part, label, week)
                    _add(total, part)
                slot = weeks.setdefault(key, {})
                slot.update(classes)
                if total:
                    slot["ALL WHEAT"] = _record(total, label, week)
    return weeks


def download_rows(start=START):
    query = urllib.parse.urlencode({
        "$select": "date,myear,commodity,type,sum(accexportscmy) as acc,sum(outsalescmy) as outs,sum(totcommcmy) as tot,sum(wkexportscmy) as wk,sum(netsalescmy) as net",
        "$where": f"date >= '{start}' AND (commodity='Corn' OR commodity='Soybeans' OR commodity='Wheat')",
        "$group": "date,myear,commodity,type",
        "$order": "date",
        "$limit": "50000",
    }, safe="$',=()")
    req = urllib.request.Request(SOURCE + "?" + query, headers={"User-Agent": "commodity-terminal"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        payload = json.load(resp)
    if not isinstance(payload, list) or not payload:
        raise ValueError("AgTransport export-sales query returned no rows")
    return payload


def merge_public_history(weeks, rows):
    """Fill weeks that the weekly FAS file does not already carry. Existing weeks win."""
    built = rows_to_weeks(rows)
    added = 0
    for iso, comms in built.items():
        dest = weeks.setdefault(iso, {})
        for name, rec in comms.items():
            if name in dest:
                continue
            if rec.get("accumulated_exports") is None or rec.get("outstanding_sales") is None:
                continue
            dest[name] = rec
            added += 1
    return added
