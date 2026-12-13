#!/usr/bin/env python3
"""Weekly crop progress from NASS, Conab, and FranceAgriMer.

Buenos Aires Grain Exchange returns 403, and the Canadian provincial crop
reports are PDF layouts that change through the season, so those origins are
not fetched.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone

import openpyxl
import xlrd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from desk_parse import (  # noqa: E402
    parse_conab_grid,
    parse_france_condition,
    parse_france_stage,
    parse_progress_report,
)
from fetch_processing import esmis_txt, get  # noqa: E402
from not_released import placeholder_reason, skip_if_unreleased  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "crop_progress.json")
ESMIS = "https://esmis.nal.usda.gov"
CONAB_INDEX = "https://www.gov.br/conab/pt-br/atuacao/informacoes-agropecuarias/safras/progresso-de-safra"
FR_BASE = "https://cereobs.franceagrimer.fr/cereobs-sp/api/public/"
UA = {"User-Agent": "Mozilla/5.0", "Accept": "*/*"}

US_KEEP = ("Corn", "Soybean", "Wheat", "Cotton")
# Crops on the desk. Durum, barley, oats, sorghum, sunflower, rice and peanuts
# are not stored. Rapeseed is kept when a source actually publishes it.
KEEP_CROPS = {"Corn", "Soybeans", "Wheat", "Soft wheat", "Cotton", "Rapeseed", "Canola"}
FR_STAGE = {
    "Semis": "Planted", "Levée": "Emerged", "Début tallage": "Tillering",
    "Épiaison": "Headed", "Floraison": "Flowering", "Récolte": "Harvested",
}
FR_CROP = {
    "Blé tendre": "Soft wheat",
    "Maïs grain": "Corn",
    "Maïs": "Corn",
    "Colza": "Rapeseed",
}
# Céré'Obs puts the crop in the filename: BT blé tendre, MA maïs, CZ colza.
FR_CODE = {"BT": "Soft wheat", "MA": "Corn", "CZ": "Rapeseed"}


def _get_text(url):
    return get(url).decode("utf-8", "replace")


def _progress_columns(row):
    cols = {c["date"]: c["value"] for c in row["values"]["columns"] if c.get("date")}
    if not cols:
        return None, None, None, None
    week = max(cols)
    prevs = [d for d in cols if d < week and d[:4] == week[:4]]
    prev = max(prevs) if prevs else None
    year = str(int(week[:4]) - 1)
    agos = [d for d in cols if d[:4] == year]
    ago = max(agos) if agos else None
    return week, cols.get(week), cols.get(prev) if prev else None, cols.get(ago) if ago else None


def _us_item(title):
    low = title.lower().strip()
    if low.startswith("winter wheat"):
        item = title[len("Winter wheat"):].strip(" -") if title.lower().startswith("winter wheat") else title
        # Keep the case of the source title after the crop name.
        item = re.sub(r"(?i)^winter wheat", "", title).strip(" -")
        return "Wheat", item or "Winter wheat"
    if low.startswith("spring wheat"):
        item = re.sub(r"(?i)^spring wheat", "", title).strip(" -")
        return "Wheat", ("Spring " + item).strip()
    if low.startswith("soybean"):
        item = re.sub(r"(?i)^soybeans?", "", title).strip(" -")
        return "Soybeans", item or "Soybeans"
    if low.startswith("corn"):
        return "Corn", re.sub(r"(?i)^corn", "", title).strip(" -") or "Corn"
    if low.startswith("cotton"):
        return "Cotton", re.sub(r"(?i)^cotton", "", title).strip(" -") or "Cotton"
    return None, None


def fetch_us():
    urls = esmis_txt("crop-progress", re.compile(r"^prog\d+\.txt$"), limit=20)
    if not urls:
        raise RuntimeError("no NASS crop progress text file")
    parsed = []
    season_over = False
    first = True
    for url in urls:
        blob = get(url)
        if first:
            skip_if_unreleased(blob, "NASS Crop Progress")
            first = False
        elif placeholder_reason(blob):
            print(f"  skip unreleased {url.rsplit('/', 1)[-1]}", flush=True)
            continue
        text = blob.decode("utf-8", "replace")
        if "last weekly Crop Progress report" in text:
            season_over = True
        row = parse_progress_report(text)
        row["url"] = url
        parsed.append(row)
        # Stop once corn and soybean conditions have both been seen, plus the latest file.
        crops = {c["crop"].lower() for report in parsed for c in report["conditions"]}
        if "corn" in crops and any(c.startswith("soybean") for c in crops) and len(parsed) >= 14:
            break
    rows = []
    seen = set()
    keep = {"Planted", "Emerged", "Harvested"}
    for report in parsed:
        for prog in report["progress"]:
            crop, item = _us_item(prog["title"])
            if not crop or item not in keep or (crop, item) in seen:
                continue
            seen.add((crop, item))
            week, cur, prev, ago = _progress_columns(prog)
            if crop not in KEEP_CROPS:
                continue
            rows.append({
            "origin": "United States",
            "crop": crop,
            "item": item,
            "week": week,
            "current": cur,
            "prev_week": prev,
            "last_year": ago,
            "avg5": prog["values"]["average"],
            "avg_note": "Five-year average printed in the NASS table.",
            "scope": prog.get("scope"),
            "note": prog.get("note"),
        })
    # Most recent condition for each crop, and the report seven days earlier when we have it.
    by_crop = {}
    for report in parsed:
        for cond in report["conditions"]:
            by_crop.setdefault(cond["crop"], []).append(cond)
    for crop, series in by_crop.items():
        mapped, detail = _us_item(crop)
        if not mapped or mapped not in KEEP_CROPS:
            continue
        label = "Good to excellent"
        if detail and detail not in ("Corn", "Soybeans", "Cotton", "Wheat", "Winter wheat"):
            label = detail + ", good to excellent"
        series = sorted(series, key=lambda r: r["week"] or "")
        current = series[-1]
        prev = None
        if len(series) >= 2:
            earlier = series[-2]["week"]
            if earlier and current["week"]:
                gap = (datetime.strptime(current["week"], "%Y-%m-%d") - datetime.strptime(earlier, "%Y-%m-%d")).days
                if 5 <= gap <= 10:
                    prev = series[-2]["good_excellent"]
        rows.append({
            "origin": "United States",
            "crop": mapped,
            "item": label,
            "week": current["week"],
            "current": current["good_excellent"],
            "prev_week": prev,
            "last_year": None,
            "avg5": None,
            "avg_note": "NASS does not print a five-year average on the condition table.",
            "scope": current.get("scope"),
            "note": "Good plus excellent, the published columns added. Not a printed total.",
        })
    return {
        "origin": "United States",
        "source": "USDA NASS Crop Progress",
        "url": parsed[0]["url"],
        "release": parsed[0].get("release"),
        "week": rows[0]["week"] if rows else None,
        "season_over": season_over,
        "rows": rows,
    }


def _conab_book():
    from curl_cffi import requests as creq
    html = creq.get(CONAB_INDEX, impersonate="chrome", timeout=60).text
    folders = re.findall(r'href="([^"]*acompanhamento-das-lavouras-[^"/]+)"', html)
    if not folders:
        raise RuntimeError("Conab progress index has no weekly folder")
    # The index lists the newest week first.
    seen = []
    for folder in folders:
        if folder not in seen:
            seen.append(folder)
    page = creq.get(seen[0], impersonate="chrome", timeout=60)
    links = re.findall(r'href="([^"]*plantio[^"]*)"', page.text, re.I)
    if not links:
        raise RuntimeError("Conab week page has no planting file")
    url = links[0]
    url = re.sub(r"/view$", "", url)
    if not url.startswith("http"):
        url = "https://www.gov.br" + url
    blob = creq.get(url, impersonate="chrome", timeout=90).content
    if blob[:2] != b"PK":
        blob = creq.get(url + "/@@download/file", impersonate="chrome", timeout=90).content
    if blob[:2] != b"PK":
        raise RuntimeError("Conab link was not an xlsx file")
    return url, blob


def fetch_brazil():
    url, blob = _conab_book()
    book = openpyxl.load_workbook(__import__("io").BytesIO(blob), data_only=True, read_only=True)
    grid = [list(row) for row in book.worksheets[0].iter_rows(values_only=True)]
    report, parsed = parse_conab_grid(grid)
    rows = []
    for row in parsed:
        if row["crop"] not in KEEP_CROPS:
            continue
        rows.append({
            "origin": "Brazil",
            "crop": row["crop"],
            "item": row["item"],
            "week": row["week"],
            "current": row["current"],
            "prev_week": row["prev_week"],
            "last_year": row["last_year"],
            "avg5": row["avg5"],
            "avg_note": "Five-year average printed by Conab.",
            "scope": row["scope"],
            "note": "National figure is the producing states Conab totals. Harvest is the share of area planted to date.",
        })
    if not rows:
        raise RuntimeError("Conab workbook had no national progress rows")
    return {
        "origin": "Brazil",
        "source": "Conab Progresso de Safra",
        "url": url,
        "release": report,
        "week": report,
        "season_over": False,
        "rows": rows,
    }


def _fr_get(path):
    req = urllib.request.Request(FR_BASE + path, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def france_publication(label):
    """Crop for a national Céré'Obs filename, or None when it is not on the desk."""
    match = re.search(r"_([A-Z]{2})(?:_[A-Z]+)?\.xls$", label or "")
    if not match:
        return None
    return FR_CODE.get(match.group(1))


def fetch_france():
    payload = json.loads(_fr_get("publications/getPublicationParDerniereSemaine").decode("utf-8"))
    rows = []
    week = None
    source_url = FR_BASE + "publications/getPublicationParDerniereSemaine"
    for item in payload:
        label = item.get("libellePublication") or ""
        if not label.endswith(".xls") or "_France_" not in label:
            continue
        if france_publication(label) is None:
            continue
        region = item.get("region")
        if isinstance(region, dict) and region.get("libelleRegion") not in (None, "", "France"):
            continue
        blob = _fr_get("publications/rapportExcel?idPublication=" + str(item["id"]))
        if blob[:4] != b"\xd0\xcf\x11\xe0":
            continue
        book = xlrd.open_workbook(file_contents=blob)
        grid = [
            [book.sheet_by_index(0).cell_value(r, c) for c in range(book.sheet_by_index(0).ncols)]
            for r in range(book.sheet_by_index(0).nrows)
        ]
        if label.startswith("CO_Stades_"):
            parsed = parse_france_stage(grid)
        elif label.startswith("CO_Conditions_"):
            parsed = parse_france_condition(grid)
        else:
            continue
        if not parsed or parsed.get("current") is None:
            continue
        crop = FR_CROP.get(parsed["crop"])
        if not crop:
            continue
        week_iso = parsed.get("week")
        if not week_iso:
            fin = (item.get("semaineObservation") or {}).get("dateFin") or ""
            week_iso = fin[:10] or None
        rows.append({
            "origin": "France",
            "crop": crop,
            "item": FR_STAGE.get(parsed["item"], parsed["item"]),
            "week": week_iso,
            "current": parsed["current"],
            "prev_week": parsed.get("prev_week"),
            "last_year": parsed.get("last_year"),
            "avg5": parsed.get("avg5"),
            "avg_note": "Five-year average printed by FranceAgriMer." if parsed.get("avg5") is not None else "",
            "scope": "Moyenne France",
            "note": parsed.get("note") or "National average printed by Céré'Obs.",
        })
        if parsed.get("week"):
            week = parsed["week"]
    if not rows:
        raise RuntimeError("FranceAgriMer published no national xls this week")
    return {
        "origin": "France",
        "source": "FranceAgriMer Céré'Obs",
        "url": "https://cereobs.franceagrimer.fr/cereobs-sp/",
        "release": week,
        "week": week,
        "season_over": False,
        "rows": rows,
    }


def main():
    origins = []
    errors = []
    for name, fn in (("United States", fetch_us), ("Brazil", fetch_brazil), ("France", fetch_france)):
        print(name, flush=True)
        try:
            origins.append(fn())
            print(f"  {len(origins[-1]['rows'])} rows", flush=True)
        except Exception as exc:
            errors.append(f"{name}: {exc}")
            print(f"  FAILED {exc}", flush=True)
    if not origins:
        raise SystemExit("no crop progress source could be read: " + "; ".join(errors))
    payload = {
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "origins": origins,
        "skipped": [
            "Buenos Aires Grain Exchange (bolsadecereales.com) returned 403.",
            "Provincial canola yields are in the prairie crop-report file. Weekly progress percentages from those reports are not parsed.",
            "Indonesia GAPKI does not publish a stable machine-readable balance.",
        ],
        "errors": errors,
    }
    text = json.dumps(payload, indent=2)
    json.loads(text)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    print(f"wrote {OUT}", flush=True)
    if errors:
        # A partial file is still useful, but the workflow should notice.
        raise SystemExit("partial crop progress: " + "; ".join(errors))


if __name__ == "__main__":
    main()
