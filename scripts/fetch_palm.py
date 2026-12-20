#!/usr/bin/env python3
"""Malaysia MPOB monthly palm oil supply and demand.

The summary page is fetched from GitHub Actions. This machine often cannot
reach bepi.mpob.gov.my. A not-yet-published month is left blank.
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from not_released import skip_if_unreleased  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "palm.json")
BASE = "https://bepi.mpob.gov.my/stat/web_report1.php?val={year}84"

MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "june": 6,
    "jul": 7, "july": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def _cells(row):
    parts = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, flags=re.I | re.S)
    out = []
    for part in parts:
        text = re.sub(r"<[^>]+>", " ", part)
        text = re.sub(r"&nbsp;", " ", text, flags=re.I)
        text = re.sub(r"\s+", " ", text).strip()
        out.append(text)
    return out


def _num(text):
    cleaned = text.replace(",", "").replace(" ", "")
    cleaned = re.sub(r"\([pr]\)", "", cleaned, flags=re.I)
    if cleaned in ("", "-", "–"):
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _month(token, default_year):
    token = token.strip()
    m = re.match(r"([A-Za-z]+)\s*'?(\d{2,4})?", token)
    if not m or m.group(1).lower() not in MONTHS:
        return None
    month = MONTHS[m.group(1).lower()]
    year_bit = m.group(2)
    if not year_bit:
        return ("", month)
    year = int(year_bit)
    if year < 100:
        year += 2000
    return (year, month)


def parse_mpob_html(html, default_year):
    """Monthly crude palm oil production, palm oil trade, and palm oil stocks."""
    rows = [_cells(row) for row in re.findall(r"<tr[^>]*>(.*?)</tr>", html, flags=re.I | re.S)]
    rows = [row for row in rows if any(row)]
    header = None
    for row in rows:
        months = [_month(cell, default_year) for cell in row]
        if sum(1 for item in months if item) >= 4:
            header = months
            break
    if not header:
        raise ValueError("MPOB month header was not found")
    section = ""
    series = {"production": {}, "exports": {}, "imports": {}, "stocks": {}}
    wanted = {
        "production": ("crude palm oil",),
        "stocks": ("palm oil",),
        "exports": ("palm oil",),
        "imports": ("palm oil (cpo+ppo)", "palm oil (cpo + ppo)"),
    }
    for row in rows:
        label = row[0].lower().strip() if row else ""
        if "production" in label and "tonne" in label:
            section = "production"
            continue
        if "closing stock" in label:
            section = "stocks"
            continue
        if label.startswith("export"):
            section = "exports"
            continue
        if label.startswith("import"):
            section = "imports"
            continue
        if not section or not label:
            continue
        names = wanted[section]
        if not any(label.startswith(name) or label == name for name in names):
            continue
        # The first matching row in a section is the total we want. Skip later repeats.
        if series[section]:
            continue
        values = row[1:]
        for i, period in enumerate(header[1:]):
            if not period or i >= len(values):
                continue
            year, month = period
            if year == "":
                year = default_year if month > 1 or default_year else default_year
                # December of the previous year is labelled with its own year.
            if not isinstance(year, int):
                continue
            value = _num(values[i])
            if value is None or value == 0:
                continue
            series[section][f"{year:04d}-{month:02d}"] = value
    if not series["production"]:
        raise ValueError("MPOB crude palm oil production row was not found")
    return series


def _get(url):
    from http_get import get_bytes
    blob = get_bytes(url, timeout=90, accept="text/html", attempts=4)
    skip_if_unreleased(blob, "MPOB")
    return blob.decode("utf-8", "replace")


def main():
    now = datetime.now(timezone.utc).year
    merged = {"production": {}, "exports": {}, "imports": {}, "stocks": {}}
    urls = []
    for year in range(now - 6, now + 1):
        url = BASE.format(year=year)
        try:
            html = _get(url)
        except Exception as exc:
            print(f"  {year} failed: {exc}", flush=True)
            continue
        if "Crude Palm Oil" not in html and "CRUDE PALM OIL" not in html.upper():
            print(f"  {year} has no palm table", flush=True)
            continue
        parsed = parse_mpob_html(html, year)
        for key, values in parsed.items():
            merged[key].update(values)
        urls.append(url)
        print(f"  {year} production months {len(parsed['production'])}", flush=True)
    previous = None
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as handle:
            previous = json.load(handle)
    latest_year = str(now)
    have_current = any(period.startswith(latest_year) for period in merged["production"])
    if not merged["production"] or not have_current:
        if previous and previous.get("series", {}).get("production"):
            print("MPOB current year did not parse. Previous file left in place.", flush=True)
            raise SystemExit("MPOB summary pages did not parse")
        raise SystemExit("MPOB summary pages did not parse")
    if previous:
        for key, values in (previous.get("series") or {}).items():
            if key not in merged:
                continue
            for period, value in values.items():
                merged[key].setdefault(period, value)
    months = sorted(merged["production"])
    payload = {
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "source": "Malaysian Palm Oil Board, summary of the industry",
        "url": urls[-1],
        "unit": "tonnes",
        "latest_period": months[-1],
        "series": merged,
        "note": "Monthly figures as published. A zero month on the MPOB sheet is treated as not yet published. Domestic use is not a line on this summary.",
    }
    text = json.dumps(payload, indent=2)
    json.loads(text)
    with open(OUT, "w", encoding="utf-8") as handle:
        handle.write(text + "\n")
    print(f"wrote {OUT} through {months[-1]}", flush=True)


if __name__ == "__main__":
    main()
