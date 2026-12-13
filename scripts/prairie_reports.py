"""Canola yields from the Saskatchewan, Alberta, and Manitoba crop reports.

A printed provincial bushel yield is kept as published. Regional figures are
area-weighted only with areas printed in the same report, and that result is
marked calculated. A range is not a yield. Nothing is filled in.
"""
from __future__ import annotations

import csv
import io
import re
import zipfile
from datetime import datetime

# Same 50 lb bushel used for the canola yield model.
LB_PER_T = 2204.62
LB_PER_BU = 50
BU_PER_T = LB_PER_T / LB_PER_BU
# Same hectares-to-acres factor as the Canada yield row (scripts/yield_model.py).
SHEET_ACRES_PER_HA = 2.47105

MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}


def html_text(html):
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", html or "")
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = text.replace("&nbsp;", " ").replace("&#160;", " ")
    return re.sub(r"[ \t]+", " ", text)


def _iso(month, day, year):
    return f"{int(year):04d}-{MONTHS[month.lower()]:02d}-{int(day):02d}"


def _bushels(text, pattern):
    match = re.search(pattern, text or "", re.I)
    if not match:
        return None
    return float(match.group(1))


def parse_saskatchewan(text):
    """Provincial canola bushels from the Saskatchewan Agriculture crop report."""
    flat = html_text(text) if "<" in (text or "")[:500] else (text or "")
    flat = re.sub(r"\s+", " ", flat)
    yield_bu = _bushels(flat, r"(\d+(?:\.\d+)?)\s+bushels per acre for canola")
    period = re.search(
        r"For the Period\s+([A-Za-z]+)\s+(\d{1,2})\s+to\s+(\d{1,2}),\s+(\d{4})",
        flat,
    )
    report_date = None
    period_label = None
    if period:
        report_date = _iso(period.group(1), period.group(3), period.group(4))
        period_label = f"{period.group(1)} {period.group(2)} to {period.group(3)}, {period.group(4)}"
    return {
        "province": "Saskatchewan",
        "yield_bu_ac": yield_bu,
        "calculated": False,
        "report_date": report_date,
        "period": period_label,
        "avg5_bu_ac": None,
        "avg10_bu_ac": None,
    }


def parse_alberta(text):
    """Provincial dryland canola yield from an Alberta Crop Report."""
    flat = re.sub(r"\s+", " ", text or "")
    yield_bu = _bushels(flat, r"canola is expected to yield\s+(\d+(?:\.\d+)?)\s+bushels/acre")
    if yield_bu is None:
        row = re.search(r"Canola\s+((?:\d+(?:\.\d+)?\s+){5}\d+(?:\.\d+)?)", flat)
        if row:
            yield_bu = float(row.group(1).split()[-1])
    dated = re.search(
        r"as of\s+([A-Za-z]+)\s+(\d{1,2}),\s+(\d{4})",
        flat,
        re.I,
    )
    report_date = _iso(dated.group(1), dated.group(2), dated.group(3)) if dated else None
    return {
        "province": "Alberta",
        "yield_bu_ac": yield_bu,
        "calculated": False,
        "report_date": report_date,
        "period": None,
        "avg5_bu_ac": None,
        "avg10_bu_ac": None,
    }


def parse_manitoba(text):
    """A Manitoba yield only when one provincial bushel figure is printed.

    A range such as 40 to 70 bushels per acre is not a yield.
    """
    flat = re.sub(r"\s+", " ", text or "")
    yield_bu = _bushels(
        flat,
        r"canola (?:is|was) (?:expected to|estimated to|reported to) yield\s+(\d+(?:\.\d+)?)\s+bu",
    )
    if yield_bu is None:
        single = re.search(
            r"provincial canola yield(?: estimate)?(?: of| is|:)\s+(\d+(?:\.\d+)?)\s+bu",
            flat,
            re.I,
        )
        if single:
            yield_bu = float(single.group(1))
    dated = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),?\s+(\d{4})", flat)
    report_date = _iso(dated.group(1), dated.group(2), dated.group(3)) if dated else None
    return {
        "province": "Manitoba",
        "yield_bu_ac": yield_bu,
        "calculated": False,
        "report_date": report_date,
        "period": None,
        "avg5_bu_ac": None,
        "avg10_bu_ac": None,
    }


def area_weight(parts):
    """Weight (yield, area) pairs. Area must be printed, not estimated.

    parts: list of {yield_bu_ac, area}. A missing yield is left out.
    """
    used = [p for p in parts if p.get("yield_bu_ac") is not None and p.get("area")]
    total = sum(p["area"] for p in used)
    if not used or not total:
        return None, []
    weighted = sum(p["yield_bu_ac"] * p["area"] for p in used) / total
    detail = []
    for part in used:
        detail.append({
            "name": part.get("name"),
            "yield_bu_ac": part["yield_bu_ac"],
            "area": part["area"],
            "weight": part["area"] / total,
        })
    return weighted, detail


def statcan_canola_acres(csv_bytes_or_text):
    """Latest harvested canola area in acres, by province, from table 32-10-0359."""
    if isinstance(csv_bytes_or_text, (bytes, bytearray)) and csv_bytes_or_text[:2] == b"PK":
        zf = zipfile.ZipFile(io.BytesIO(csv_bytes_or_text))
        name = next(n for n in zf.namelist() if n.endswith(".csv") and "meta" not in n.lower())
        handle = io.TextIOWrapper(zf.open(name), encoding="utf-8-sig")
    elif isinstance(csv_bytes_or_text, (bytes, bytearray)):
        handle = io.StringIO(csv_bytes_or_text.decode("utf-8-sig"))
    else:
        handle = io.StringIO(csv_bytes_or_text)
    found = {}
    year = None
    for row in csv.DictReader(handle):
        if row.get("Type of crop") != "Canola (rapeseed)":
            continue
        if row.get("Harvest disposition") != "Harvested area (acres)":
            continue
        geo = row.get("GEO")
        if geo not in ("Saskatchewan", "Alberta", "Manitoba", "Canada"):
            continue
        if not row.get("VALUE"):
            continue
        y = int(row["REF_DATE"][:4])
        found.setdefault(geo, {})[y] = float(row["VALUE"])
    if "Canada" not in found:
        return None, {}
    year = max(found["Canada"])
    acres = {geo: years.get(year) for geo, years in found.items() if years.get(year)}
    return year, acres


def national_production_1000mt(thousand_acres, yield_bu):
    """Canada production from the sheet's harvested area, not the provinces that printed a yield.

    thousand_acres is the national harvested area already on the Canada sheet.
    Yield is bushels per acre. The result is thousand tonnes at BU_PER_T.
    """
    if thousand_acres is None or yield_bu is None:
        return None
    return round(float(thousand_acres) * float(yield_bu) / BU_PER_T, 1)


def sheet_thousand_acres(sd):
    """National harvested area, thousand acres, the same figure the Canada sheet shows."""
    crop = ((sd or {}).get("crops") or {}).get("canola") or {}
    rec = (crop.get("years") or {}).get(crop.get("forecast_year")) or {}
    if not isinstance(rec, dict):
        return None
    if rec.get("src") == "StatsCan" and rec.get("ac_harv") is not None:
        return round(float(rec["ac_harv"]), 1)
    if rec.get("ha_harv") is not None:
        return round(float(rec["ha_harv"]) * SHEET_ACRES_PER_HA, 1)
    return None


def weighted_canola(provinces, acres, year, national_thousand_acres=None):
    """Weight provincial yields by StatCan harvested area. Missing yields drop out.

    production_1000mt is the national harvested area times that yield.
    Provincial acres are the weights only.
    """
    parts = []
    for name in ("Saskatchewan", "Alberta", "Manitoba"):
        rec = provinces.get(name) or {}
        parts.append({
            "name": name,
            "yield_bu_ac": rec.get("yield_bu_ac"),
            "area": (acres or {}).get(name),
        })
    yield_bu, detail = area_weight(parts)
    rounded = None if yield_bu is None else round(yield_bu, 2)
    missing = [name for name in ("Saskatchewan", "Alberta", "Manitoba")
               if (provinces.get(name) or {}).get("yield_bu_ac") is None]
    return {
        "yield_bu_ac": rounded,
        "calculated": True,
        "weights": detail,
        "area_year": year,
        "national_thousand_acres": national_thousand_acres,
        "production_1000mt": national_production_1000mt(national_thousand_acres, rounded),
        "missing": missing,
    }


def hover_text(provinces, weighted):
    """Method for the yield hover. Production uses the national sheet area."""
    bits = []
    for name in ("Saskatchewan", "Alberta", "Manitoba"):
        rec = provinces.get(name) or {}
        if rec.get("yield_bu_ac") is None:
            bits.append(f"{name}: not available.")
            continue
        when = rec.get("report_date") or "undated"
        bits.append(f"{name} {rec['yield_bu_ac']} bu/acre, report {when}.")
    weights = []
    for item in weighted.get("weights") or []:
        pct = item["weight"] * 100
        weights.append(f"{item['name']} {item['yield_bu_ac']} bu/acre on {item['area']:,.0f} acres ({pct:.1f}%)")
    calc = "Calculated. " + "; ".join(weights) + "." if weights else "Calculated yield is not available."
    year = weighted.get("area_year")
    area = f" Weights are Statistics Canada table 32-10-0359 harvested canola area, {year}." if year else ""
    national = weighted.get("national_thousand_acres")
    yld = weighted.get("yield_bu_ac")
    prod = weighted.get("production_1000mt")
    if prod is None or national is None or yld is None:
        prod_line = " Implied Canada production is not available."
    else:
        missing_mb = "Manitoba" in (weighted.get("missing") or [])
        mb = " Manitoba printed no provincial yield." if missing_mb else ""
        prod_line = (
            f" Model estimate. Implied production {prod:,.1f} thousand tonnes is "
            f"{float(national):,.1f} thousand acres, the national harvested area on the sheet, "
            f"times {yld} bu/acre, converted at {BU_PER_T:.4f} bushels per tonne. "
            f"The yield is the SK/AB area-weighted average.{mb}"
        )
    return calc + area + " " + " ".join(bits) + prod_line


def production_1000mt(acres, yield_bu):
    if acres is None or yield_bu is None:
        return None
    return acres * yield_bu / BU_PER_T / 1000.0
