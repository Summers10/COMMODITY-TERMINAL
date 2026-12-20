#!/usr/bin/env python3
"""Australian canola exports from the ABS International Merchandise Trade file.

The ABS Data API publishes SITC 3-digit export values only. Canola quantity
is SITC 22261, rape or colza seeds, in the detailed monthly exports file
released from the ABS customs extract. Each saved figure is the sum of the
published gross-weight tonnes for that month. A month with no published row
is left out. Nothing is filled in.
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
from urllib.request import Request, urlopen

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "abs_canola.json")
CATALOGUE = "https://catalogue.data.infrastructure.gov.au/dataset/abs-data-for-international-merchandise-trade"
RESOURCE = "https://catalogue.data.infrastructure.gov.au/dataset/abs-data-for-international-merchandise-trade/resource/46d46443-58ba-42b4-bbeb-45c021b8257a"
FALLBACK_ZIP = "https://aueprod01ckanstg.blob.core.windows.net/public-catalogue/public/46d46443-58ba-42b4-bbeb-45c021b8257a/exports.csv.zip"
SITC = "22261"
SITC_NAME = "Rape or colza seeds, whether or not broken (excl. flours and meals)"
MONTHS = {
    "January": 1, "February": 2, "March": 3, "April": 4, "May": 5, "June": 6,
    "July": 7, "August": 8, "September": 9, "October": 10, "November": 11, "December": 12,
}
UA = "Mozilla/5.0 (compatible; WinnipegCommodityTrading/1.0)"


def fetch(url, timeout=180):
    req = Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urlopen(req, timeout=timeout) as resp:
        return resp.read(), resp.getheader("Content-Type") or "", resp.geturl()


def discover_zip():
    """Find the current Exports from July 2020 ZIP. Prefer the catalogue page."""
    pages = [CATALOGUE, RESOURCE]
    found = []
    for page in pages:
        try:
            body, _, _ = fetch(page, timeout=60)
        except Exception as exc:
            print(f"Catalogue page unavailable ({page}): {exc}", file=sys.stderr)
            continue
        text = body.decode("utf-8", "replace")
        for url in re.findall(r"https://[^\"'\s>]+exports\.csv\.zip", text, flags=re.I):
            if url not in found:
                found.append(url)
        for href in re.findall(r'href="([^"]+)"', text):
            if "exports.csv.zip" in href.lower() or href.endswith("/download"):
                url = href if href.startswith("http") else "https://catalogue.data.infrastructure.gov.au" + href
                if url not in found:
                    found.append(url)
    if FALLBACK_ZIP not in found:
        found.append(FALLBACK_ZIP)
    last_error = None
    for url in found:
        try:
            req = Request(url, method="HEAD", headers={"User-Agent": UA})
            with urlopen(req, timeout=60) as resp:
                length = resp.getheader("Content-Length")
                modified = resp.getheader("Last-Modified")
                print(f"ZIP {url} length={length} modified={modified}")
                return url, modified
        except Exception as exc:
            last_error = exc
            print(f"ZIP not available ({url}): {exc}", file=sys.stderr)
    raise SystemExit(f"ABS merchandise exports ZIP was not reachable: {last_error}")


def parse_month(text):
    parts = str(text or "").split()
    if len(parts) != 2 or parts[0] not in MONTHS:
        return None
    try:
        year = int(parts[1])
    except ValueError:
        return None
    return f"{year:04d}-{MONTHS[parts[0]]:02d}"


def tonnes(value):
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def aggregate(zip_bytes):
    months = {}
    rows_used = 0
    missing_weight = 0
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
        names = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        if not names:
            raise SystemExit("ABS exports ZIP had no CSV")
        with archive.open(names[0]) as raw:
            reader = csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline=""))
            needed = {"month", "sitc_code", "gross_weight_tonnes"}
            if not reader.fieldnames or not needed.issubset(set(reader.fieldnames)):
                raise SystemExit(f"ABS exports CSV columns were {reader.fieldnames}")
            for row in reader:
                if (row.get("sitc_code") or "").strip() != SITC:
                    continue
                period = parse_month(row.get("month"))
                weight = tonnes(row.get("gross_weight_tonnes"))
                if period is None:
                    continue
                if weight is None:
                    missing_weight += 1
                    continue
                rec = months.setdefault(period, {"tonnes": 0.0, "rows": 0, "name": row.get("sitc") or SITC_NAME})
                rec["tonnes"] += weight
                rec["rows"] += 1
                rows_used += 1
                if row.get("sitc"):
                    rec["name"] = row.get("sitc")
    if not months:
        raise SystemExit("ABS exports file had no SITC 22261 rows")
    series = []
    for period in sorted(months):
        rec = months[period]
        series.append({
            "period": period,
            "tonnes": rec["tonnes"],
            "rows": rec["rows"],
        })
    return series, rows_used, missing_weight, months[sorted(months)[-1]]["name"]


def main():
    zip_url, modified = discover_zip()
    print(f"Downloading {zip_url}")
    payload, _, final_url = fetch(zip_url, timeout=300)
    if payload[:2] != b"PK":
        raise SystemExit("ABS exports download was not a ZIP")
    series, rows_used, missing_weight, sitc_name = aggregate(payload)
    latest = series[-1]["period"]
    out = {
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "source": "Australian Bureau of Statistics, International Merchandise Trade exports",
        "catalogue": CATALOGUE,
        "url": final_url or zip_url,
        "file_modified": modified,
        "sitc": SITC,
        "sitc_name": sitc_name,
        "unit": "tonnes",
        "unit_note": "Gross weight tonnes, sum of the published SITC 22261 rows for the month.",
        "latest_period": latest,
        "rows_used": rows_used,
        "missing_weight_rows": missing_weight,
        "months": series,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, separators=(",", ":"))
        fh.write("\n")
    print(f"Saved {OUT}: {len(series)} months, latest {latest} {series[-1]['tonnes']} tonnes from {rows_used} rows")


if __name__ == "__main__":
    main()
