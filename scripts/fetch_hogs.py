#!/usr/bin/env python3
"""USDA NASS Quarterly Hogs and Pigs, United States inventory.

Each published figure is the one printed in a Quarterly Hogs and Pigs text
file. Later reports revise earlier quarters; the stored history keeps the
latest printed revision. A blank cell is left blank. Nothing is filled in.
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "hogs.json")
UA = {"User-Agent": "Mozilla/5.0"}
ESMIS_LIST = "https://esmis.nal.usda.gov/publication/hogs-and-pigs"
QUARTERS = (("March", 3), ("June", 6), ("September", 9), ("December", 12))
ITEMS = (
    ("All hogs and pigs", "all_hogs"),
    ("Kept for breeding", "breeding"),
    ("Market", "market"),
    ("Under 50 pounds", "under_50"),
    ("50-119 pounds", "pounds_50_119"),
    ("120-179 pounds", "pounds_120_179"),
    ("180 pounds and over", "pounds_180_plus"),
)
ITEM_RE = re.compile(
    r"^\s*(All hogs and pigs|Kept for breeding|Market|Under 50 pounds|"
    r"50-119 pounds|120-179 pounds|180 pounds and over)\s*\.*:\s*(.*)$"
)
QUARTER_RE = re.compile(r"^\s*(March|June|September|December) 1 inventory\b")
YEAR_RE = re.compile(
    r"Item\s*:\s*(\d{4})\s*:\s*(\d{4})\s*:",
    re.I,
)


def get(url, timeout=40):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from http_get import get_bytes
    return get_bytes(url, timeout=timeout, headers=UA)


def num(raw):
    return int(str(raw).replace(",", ""))


def parse_hogs(text: str) -> dict:
    """United States inventory table. Percents are the printed ones."""
    title = "Hogs and Pigs Inventory by Class, Weight Group, and Quarter - United States:"
    starts = [m.start() for m in re.finditer(re.escape(title), text)]
    if not starts:
        raise ValueError("Hogs and Pigs U.S. inventory table not found")
    block = text[starts[-1]:]
    year_m = YEAR_RE.search(block)
    if not year_m:
        # Older files put the years on the following line.
        year_m = re.search(r":\s*(\d{4})\s*:\s*(\d{4})\s*:", block)
    if not year_m:
        raise ValueError("Hogs and Pigs year columns not found")
    year_ago, year = int(year_m.group(1)), int(year_m.group(2))
    if year != year_ago + 1:
        raise ValueError(f"Hogs and Pigs years are not consecutive: {year_ago}, {year}")
    quarters = {}
    current = None
    for line in block.splitlines():
        q = QUARTER_RE.match(line)
        if q:
            current = q.group(1)
            quarters.setdefault(current, {})
            continue
        if current is None:
            continue
        if line.strip().startswith("Sows Farrowing") or line.strip().startswith("Statistical Methodology"):
            break
        m = ITEM_RE.match(line)
        if not m:
            continue
        label, rest = m.group(1), m.group(2)
        key = dict(ITEMS)[label]
        if key in quarters[current]:
            continue
        nums = re.findall(r"\d[\d,]*", rest)
        if len(nums) >= 3:
            quarters[current][key] = {
                "year_ago": num(nums[0]),
                "current": num(nums[1]),
                "pct_of_year_ago": num(nums[2]),
            }
        elif len(nums) == 1:
            # Previous-year print only. The current quarter has not been estimated.
            continue
        elif nums:
            raise ValueError(f"incomplete Hogs and Pigs row: {line.strip()}")
    complete = {}
    month_of = dict(QUARTERS)
    for name, rows in quarters.items():
        missing = [key for _, key in ITEMS if key not in rows]
        if missing:
            continue
        complete[f"{year:04d}-{month_of[name]:02d}-01"] = rows
    if not complete:
        raise ValueError("no complete Hogs and Pigs quarter in the U.S. table")
    released = re.search(r"Released (\w+ \d{1,2}, \d{4})", text)
    return {
        "year": year,
        "year_ago": year_ago,
        "released": released.group(1) if released else None,
        "quarters": complete,
    }


def _esmis_index():
    """Map hgpgMMYY.txt to an ESMIS URL, including older paginated lists."""
    found = {}
    for page in ("", "?page=1", "?page=2", "?page=3"):
        try:
            html = get(ESMIS_LIST + page, timeout=30).decode("utf-8", "replace")
        except Exception:
            continue
        for href in re.findall(r'href="([^"]*hgpg\d{4}\.txt)"', html, re.I):
            slug = href.rsplit("/", 1)[-1].lower()
            if href.startswith("/"):
                href = "https://esmis.nal.usda.gov" + href
            found[slug] = href
    return found


def fetch_hogs_quarter(year, month, esmis=None):
    slug = f"hgpg{month:02d}{year % 100:02d}.txt"
    nass = f"https://release.nass.usda.gov/reports/{slug}"
    try:
        text = get(nass, timeout=25).decode("latin-1", "replace")
        if "Quarterly Hogs and Pigs" in text and "All hogs and pigs" in text:
            return text, nass
    except Exception:
        text = ""
    href = (esmis or {}).get(slug)
    if not href:
        return None, None
    text = get(href, timeout=40).decode("latin-1", "replace")
    if "Quarterly Hogs and Pigs" in text and "All hogs and pigs" in text:
        return text, href
    return None, None


def hogs_history():
    """Quarterly U.S. inventory from March 2021 through the latest release.

    Later reports overwrite earlier prints of the same quarter. A quarter the
    latest report has not estimated is left out.
    """
    today = date.today()
    esmis = None
    history = {}
    reports = []
    year, month = 2021, 3
    while date(year, month, 1) <= today:
        text, url = fetch_hogs_quarter(year, month, esmis)
        if not text:
            if esmis is None:
                esmis = _esmis_index()
            text, url = fetch_hogs_quarter(year, month, esmis)
        as_of = f"{year:04d}-{month:02d}-01"
        if text:
            try:
                parsed = parse_hogs(text)
            except ValueError as e:
                print(f"  skip {as_of}: {e}", file=sys.stderr)
                parsed = None
            if parsed:
                reports.append({
                    "as_of": as_of,
                    "released": parsed["released"],
                    "source_url": url,
                    "year": parsed["year"],
                })
                for stamp, rows in parsed["quarters"].items():
                    history[stamp] = {
                        "as_of": stamp,
                        "released": parsed["released"],
                        "source_url": url,
                        "rows": rows,
                    }
        elif date(year, month, 1) < date(today.year, ((today.month - 1) // 3) * 3 + 1, 1):
            print(f"  missing {as_of}: no NASS or ESMIS file", file=sys.stderr)
        month += 3
        if month > 12:
            month = 3
            year += 1
    rows = [history[k] for k in sorted(history)]
    if len(rows) < 8:
        raise ValueError(f"only {len(rows)} Hogs and Pigs quarters parsed")
    latest_report = reports[-1] if reports else None
    if not latest_report:
        raise ValueError("no Quarterly Hogs and Pigs report parsed")
    latest_as_of = rows[-1]["as_of"]
    if latest_as_of < latest_report["as_of"]:
        raise ValueError(
            f"latest report {latest_report['as_of']} did not print that quarter"
        )
    return rows, latest_report


def main():
    previous = {}
    if os.path.exists(OUT):
        with open(OUT) as f:
            previous = json.load(f)
    try:
        rows, latest = hogs_history()
    except Exception as e:
        print(f"FAIL hogs: {e}", file=sys.stderr)
        if previous.get("inventory"):
            print("Previous Hogs and Pigs file left in place.", file=sys.stderr)
        sys.exit(1)
    doc = {
        "source": "USDA NASS Quarterly Hogs and Pigs",
        "updated": date.today().isoformat(),
        "unit": "1,000 head",
        "latest": {
            "as_of": rows[-1]["as_of"],
            "released": latest.get("released") or rows[-1].get("released"),
            "source_url": latest.get("source_url") or rows[-1].get("source_url"),
        },
        "inventory": rows,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w") as f:
        json.dump(doc, f)
        f.write("\n")
    os.replace(tmp, OUT)
    print(f"Wrote {OUT} ({os.path.getsize(OUT):,} bytes)")
    print(f"Latest {doc['latest']['as_of']} released {doc['latest']['released']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
