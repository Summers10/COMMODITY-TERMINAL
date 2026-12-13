#!/usr/bin/env python3
"""Latest canola yield from the three prairie crop reports.

Each province is fetched on its own. A failure leaves that province null and
keeps the other two. The weighted yield uses StatCan harvested area.
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone

import pdfplumber

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_processing import get  # noqa: E402
from prairie_reports import (  # noqa: E402
    parse_alberta,
    parse_manitoba,
    parse_saskatchewan,
    hover_text,
    sheet_thousand_acres,
    statcan_canola_acres,
    weighted_canola,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "prairie_crop_reports.json")
SK_URL = (
    "https://www.saskatchewan.ca/business/agriculture-natural-resources-and-industry/"
    "agribusiness-farmers-and-ranchers/market-and-trade-statistics/crops-statistics/crop-report"
)
AB_PAGE = "https://open.alberta.ca/publications/2830245"
MB_PAGE = "https://www.gov.mb.ca/agriculture/crops/seasonal-reports/crop-report/index.html"
STATCAN = "https://www150.statcan.gc.ca/n1/tbl/csv/32100359-eng.zip"


def _pdf_text(blob):
    import io
    with pdfplumber.open(io.BytesIO(blob)) as pdf:
        return "\n".join((page.extract_text() or "") for page in pdf.pages)


def _blank(province, url, error):
    return {
        "province": province,
        "yield_bu_ac": None,
        "calculated": False,
        "report_date": None,
        "period": None,
        "url": url,
        "source": None,
        "avg5_bu_ac": None,
        "avg10_bu_ac": None,
        "error": error,
    }


def fetch_saskatchewan():
    html = get(SK_URL).decode("utf-8", "replace")
    parsed = parse_saskatchewan(html)
    parsed["url"] = SK_URL
    parsed["source"] = "Saskatchewan Agriculture Crop Report"
    parsed["error"] = None
    return parsed


def fetch_alberta():
    html = get(AB_PAGE).decode("utf-8", "replace")
    links = []
    for href in re.findall(r'href="(https://open\.alberta\.ca/dataset/[^"]+\.pdf)"', html):
        if href not in links and "calendar" not in href:
            links.append(href)
    last_error = "no Alberta crop report PDF linked"
    for url in links[:8]:
        try:
            text = _pdf_text(get(url))
        except Exception as exc:
            last_error = str(exc)
            continue
        parsed = parse_alberta(text)
        if parsed["yield_bu_ac"] is None:
            continue
        parsed["url"] = url
        parsed["source"] = "Alberta Crop Report"
        parsed["error"] = None
        return parsed
    blank = _blank("Alberta", AB_PAGE, last_error)
    return blank


def fetch_manitoba():
    html = get(MB_PAGE).decode("utf-8", "replace")
    links = []
    for href in re.findall(r'href="([^"]+crop-report-2026[^"]+\.pdf)"', html, re.I):
        if href.startswith("/"):
            href = "https://www.gov.mb.ca" + href
        if href not in links:
            links.append(href)
    last_error = "no Manitoba crop report PDF linked"
    latest = None
    for url in links[:6]:
        try:
            text = _pdf_text(get(url))
        except Exception as exc:
            last_error = str(exc)
            continue
        parsed = parse_manitoba(text)
        named = re.search(r"(20\d{2})-(\d{2})-(\d{2})", url)
        if named:
            parsed["report_date"] = named.group(0)
        parsed["url"] = url
        parsed["source"] = "Manitoba Crop Report"
        parsed["error"] = None
        if latest is None:
            latest = parsed
        if parsed["yield_bu_ac"] is not None:
            return parsed
    if latest is None:
        blank = _blank("Manitoba", MB_PAGE, last_error)
        blank["source"] = "Manitoba Crop Report"
        return blank
    latest["note"] = "The latest reports do not print a provincial canola yield in bushels per acre."
    return latest


def load_sheet_acres():
    path = os.path.join(ROOT, "data", "sd.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return sheet_thousand_acres(json.load(handle))


def build(provinces, acres_year, acres, national_thousand_acres=None):
    weighted = weighted_canola(provinces, acres, acres_year, national_thousand_acres)
    text = hover_text(provinces, weighted)
    return {
        "yield_bu_ac": weighted["yield_bu_ac"],
        "calculated": True if weighted["yield_bu_ac"] is not None else False,
        "production_1000mt": weighted["production_1000mt"],
        "area_year": acres_year,
        "weights": weighted["weights"],
        "missing": weighted["missing"],
        "provinces": provinces,
        "note": text,
    }


def main():
    provinces = {}
    errors = []
    for name, fn in (
        ("Saskatchewan", fetch_saskatchewan),
        ("Alberta", fetch_alberta),
        ("Manitoba", fetch_manitoba),
    ):
        print(name, flush=True)
        try:
            provinces[name] = fn()
            print(" ", provinces[name].get("yield_bu_ac"), provinces[name].get("url"), flush=True)
        except Exception as exc:
            errors.append(f"{name}: {exc}")
            provinces[name] = _blank(name, None, str(exc))
            print("  FAILED", exc, flush=True)
        else:
            # Manitoba often prints no provincial canola yield. Saskatchewan and
            # Alberta do. A blank from those two is a failed fetch, not a gap.
            err = (provinces[name] or {}).get("error")
            if err and name != "Manitoba":
                errors.append(f"{name}: {err}")
    acres_year, acres = None, {}
    try:
        acres_year, acres = statcan_canola_acres(get(STATCAN))
    except Exception as exc:
        errors.append(f"StatCan: {exc}")
        print("  StatCan FAILED", exc, flush=True)
    canola = build(provinces, acres_year, acres, load_sheet_acres())
    payload = {
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "crop": "Canola",
        "unit": "bu/acre",
        "statcan_url": STATCAN,
        "canola": canola,
        "errors": errors,
    }
    raw = json.dumps(payload, indent=2)
    json.loads(raw)
    with open(OUT, "w", encoding="utf-8") as handle:
        handle.write(raw + "\n")
    print(f"wrote {OUT}", flush=True)
    print(canola.get("note"), flush=True)
    if errors:
        raise SystemExit("prairie crop reports were not all read: " + "; ".join(errors))


if __name__ == "__main__":
    main()
