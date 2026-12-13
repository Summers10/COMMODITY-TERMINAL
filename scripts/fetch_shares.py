#!/usr/bin/env python3
"""Production shares for the weather regions. Official files only.

A region with no published split is omitted. The page shows a dash.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import sys
import zipfile
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from desk_parse import parse_state_production  # noqa: E402
from fetch_processing import esmis_txt, get  # noqa: E402
from not_released import skip_if_unreleased  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "region_shares.json")
ESMIS = "https://esmis.nal.usda.gov"
STATCAN = "https://www150.statcan.gc.ca/n1/tbl/csv/32100359-eng.zip"
EURO = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/apro_cpsh1"

# Weather-region label -> NASS state name, for crops where the state is the region.
US_CROPS = {
    "Corn": "Corn Area Planted",
    "Soybeans": "Soybean",
    "Wheat": "All Wheat Area",
}

EURO_CROPS = {
    "Wheat": "C1100",
    "Corn": "C1500",
    "Rapeseed/Canola": "I1110",
}
EURO_GEO = {"FR": "France", "DE": "Germany", "PL": "Poland", "RO": "Romania"}


def pct(part, whole):
    if part is None or not whole:
        return None
    return round(part / whole * 100.0, 1)


def add(book, crop, region, share, year, source, url, of):
    if share is None:
        return
    book.setdefault(crop, {})[region] = {
        "pct": share,
        "year": year,
        "source": source,
        "url": url,
        "of": of,
    }


def us_shares(book):
    urls = esmis_txt("crop-production-annual-summary", re.compile(r"^cropan\d+\.txt$"), limit=1)
    if not urls:
        raise RuntimeError("no NASS annual summary")
    blob = get(urls[0])
    skip_if_unreleased(blob, "NASS crop production annual summary")
    text = blob.decode("utf-8", "replace")
    for crop, prefix in US_CROPS.items():
        try:
            parsed = parse_state_production(text, prefix)
        except ValueError as exc:
            print(f"  US {crop}: {exc}", flush=True)
            continue
        total = parsed["rows"].get("United States", {}).get("production_k_bu")
        year = parsed["rows"]["United States"]["year"]
        for state, row in parsed["rows"].items():
            if state == "United States":
                continue
            add(book, crop, state, pct(row["production_k_bu"], total), year,
                "NASS Crop Production Annual Summary", urls[0], "US")
    print("  US states", flush=True)


def statcan_shares(book):
    blob = get(STATCAN)
    if blob[:2] != b"PK":
        raise RuntimeError("StatCan area file was not a zip")
    zf = zipfile.ZipFile(io.BytesIO(blob))
    name = next(n for n in zf.namelist() if n.endswith(".csv") and "meta" not in n.lower())
    reader = csv.DictReader(io.TextIOWrapper(zf.open(name), encoding="utf-8-sig"))
    wanted = {
        "Wheat, all": "Wheat",
        "Canola (rapeseed)": "Rapeseed/Canola",
        "Corn for grain": "Corn",
        "Soybeans": "Soybeans",
        "Oats": "Oats",
    }
    keep_geo = {"Saskatchewan", "Alberta", "Manitoba", "Canada"}
    found = {}
    for row in reader:
        if row.get("Harvest disposition") != "Production (metric tonnes)":
            continue
        crop = wanted.get(row.get("Type of crop"))
        geo = row.get("GEO")
        if not crop or geo not in keep_geo or not row.get("VALUE"):
            continue
        found.setdefault(crop, {}).setdefault(geo, {})[int(row["REF_DATE"][:4])] = float(row["VALUE"])
    for crop, geos in found.items():
        canada = geos.get("Canada") or {}
        if not canada:
            continue
        year = max(canada)
        total = canada[year]
        for prov in ("Saskatchewan", "Alberta", "Manitoba"):
            add(book, crop, prov, pct(geos.get(prov, {}).get(year), total), year,
                "Statistics Canada table 32-10-0359, production in metric tonnes", STATCAN, "Canadian")
    print("  StatCan", flush=True)


def euro_shares(book):
    for crop, code in EURO_CROPS.items():
        url = (
            f"{EURO}?format=JSON&lang=en&crops={code}&strucpro=HPRD_HUMD_EU_THS_T"
            "&geo=FR&geo=DE&geo=PL&geo=RO&geo=EU27_2020&sinceTimePeriod=2018"
        )
        payload = json.loads(get(url).decode("utf-8"))
        dims = payload["dimension"]
        geos = list(dims["geo"]["category"]["index"].keys())
        times = list(dims["time"]["category"]["index"].keys())
        size = payload["size"]
        # size is [freq, crops, strucpro, geo, time] or similar. Values are flat.
        index = {name: dims[name]["category"]["index"] for name in payload["id"]}
        values = payload.get("value") or {}
        # Reconstruct coordinates. Eurostat flattens in the order of `id`.
        ids = payload["id"]

        def lookup(geo, time):
            coords = {}
            for dim in ids:
                coords[dim] = 0
            coords["geo"] = index["geo"][geo]
            coords["time"] = index["time"][time]
            flat = 0
            for dim, n in zip(ids, size):
                flat = flat * n + coords[dim]
            raw = values.get(str(flat))
            return None if raw is None else float(raw)

        years = [t for t in times if lookup("EU27_2020", t) not in (None, 0)]
        if not years:
            print(f"  Eurostat {crop}: no EU total", flush=True)
            continue
        year = years[-1]
        total = lookup("EU27_2020", year)
        for geo, region in EURO_GEO.items():
            if geo not in index["geo"]:
                continue
            add(book, crop, region, pct(lookup(geo, year), total), int(year),
                "Eurostat apro_cpsh1, harvested production, EU standard humidity", url, "EU")
    print("  Eurostat", flush=True)


def main():
    book = {}
    errors = []
    for name, fn in (("US", us_shares), ("Canada", statcan_shares), ("EU", euro_shares)):
        try:
            fn(book)
        except Exception as exc:
            errors.append(f"{name}: {exc}")
            print(f"  {name} failed: {exc}", flush=True)
    if not book:
        raise SystemExit("no production shares were parsed: " + "; ".join(errors))
    payload = {
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "crops": book,
        "errors": errors,
        "note": "Share of the country's, or the EU's, published production. A missing region was not in that file.",
    }
    text = json.dumps(payload, indent=2)
    json.loads(text)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    print(f"wrote {OUT} crops {list(book)}", flush=True)
    if errors:
        raise SystemExit("production shares were not all read: " + "; ".join(errors))


if __name__ == "__main__":
    main()
