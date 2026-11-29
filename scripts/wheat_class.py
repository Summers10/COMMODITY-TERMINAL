"""U.S. wheat by class: ERS history plus the latest WASDE for the overlap years.

ERS Wheat Data tables 5–11 are the annual by-class supply and disappearance.
The latest WASDE replaces those years. A blank ERS cell stays blank.
"""
from __future__ import annotations

import csv
import io
import os
import re
import zipfile

ERS_PAGE = "https://www.ers.usda.gov/data-products/wheat-data"
ERS_CLASSES = {
    "Hard red winter": "Hard Red Winter",
    "Hard red spring": "Hard Red Spring",
    "Soft red winter": "Soft Red Winter",
    "White": "White",
    "Durum": "Durum",
}
CLASS_ORDER = (
    "Hard Red Winter",
    "Hard Red Spring",
    "Soft Red Winter",
    "White",
    "Durum",
)
ERS_ATTRS = {
    "Beginning stocks": "bs",
    "Production": "pr",
    "Imports": "im",
    "Total supply": "ts",
    "Food use": "food",
    "Seed use": "seed",
    "Feed and residual use": "feed",
    "Total domestic use": "dc",
    "Exports": "ex",
    "Total disappearance": "use",
    "Ending stocks": "es",
}
COMMITTED_NAME = "ers-wheat-supply-2026-11-12.csv"
COMMITTED_DATED = "2026-11-12"


def _num(raw):
    text = (raw or "").strip().replace(",", "")
    if not text:
        return None
    val = float(text)
    return int(val) if val.is_integer() else val


def parse_ers_supply(text: str) -> dict:
    """Annual marketing-year rows only. Quarterly rows are not a balance-sheet year."""
    series = {name: {} for name in CLASS_ORDER}
    reader = csv.DictReader(io.StringIO(text))
    for row in reader:
        if (row.get("Timeperiod_Desc") or "").strip() != "MY Jun-May":
            continue
        name = ERS_CLASSES.get((row.get("Commodity_Desc2") or "").strip())
        key = ERS_ATTRS.get((row.get("Attribute_Desc") or "").strip())
        if not name or not key:
            continue
        year = (row.get("Marketing_Year") or "").strip()
        match = re.match(r"(\d{4})/", year)
        if not match:
            continue
        val = _num(row.get("Amount"))
        if val is None:
            continue
        series[name].setdefault(match.group(1), {})[key] = val
    if not any(series[name] for name in CLASS_ORDER):
        raise ValueError("ERS wheat supply file had no by-class marketing years")
    return series


def merge_wheat_class(wasde: dict, ers_text: str, ers_meta: dict) -> dict:
    """ERS history, then the latest WASDE overwrites every overlapping year."""
    series = parse_ers_supply(ers_text)
    wasde_years = []
    for name in CLASS_ORDER:
        published = (wasde.get("series") or {}).get(name) or {}
        for year, fields in published.items():
            if not isinstance(fields, dict) or not fields:
                continue
            if year == "prior":
                series[name]["prior"] = dict(fields)
                continue
            series[name][year] = dict(fields)
            if year not in wasde_years:
                wasde_years.append(year)
    years = sorted({y for name in CLASS_ORDER for y in series[name] if y.isdigit()})
    if len(years) < 6:
        raise ValueError(f"wheat by class has only {len(years)} marketing years")
    wasde_years = sorted(wasde_years)
    overlap = ", ".join(f"{y}/{str(int(y)+1)[-2:]}" for y in wasde_years)
    return {
        "title": "U.S. Wheat by Class: Supply and Use",
        "unit": "million bushels",
        "classes": list(CLASS_ORDER),
        "years": years,
        "wasde_years": wasde_years,
        "wasde_number": wasde.get("wasde_number"),
        "report_month": wasde.get("report_month"),
        "prior_month": wasde.get("prior_month"),
        "source_url": wasde.get("source_url"),
        "official_url": wasde.get("official_url") or wasde.get("source_url"),
        "fetch_note": wasde.get("fetch_note"),
        "fetched_at": wasde.get("fetched_at"),
        "prior_title": next(
            (c.get("title") for c in (wasde.get("columns") or []) if c.get("role") == "prior"),
            "WASDE previous-month column, where it is printed",
        ),
        "overlap": (
            f"{overlap} use WASDE-{wasde.get('wasde_number')}. "
            "Earlier marketing years use USDA ERS Wheat Data tables 5–11."
        ),
        "ers": ers_meta,
        "series": series,
    }


def committed_supply_path() -> str:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, "data", "sources", COMMITTED_NAME)


def load_ers_supply_text(fetch_bytes) -> tuple[str, dict]:
    """Download the ERS all-years zip. On failure, use the committed official CSV."""
    try:
        page = fetch_bytes(ERS_PAGE).decode("utf-8", "replace")
        match = re.search(r'href="([^"]*wheat-data-all-years\.zip[^"]*)"', page)
        if not match:
            raise ValueError("the ERS wheat page listed no all-years zip")
        href = match.group(1)
        if href.startswith("/"):
            href = "https://www.ers.usda.gov" + href
        blob = fetch_bytes(href)
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            name = next(n for n in archive.namelist() if n.endswith("05_11_US_Supply_And_Disappearance.csv"))
            text = archive.read(name).decode("utf-8-sig")
        return text, {
            "page": ERS_PAGE,
            "file_url": href,
            "member": name,
            "via": "download",
            "dated": COMMITTED_DATED,
        }
    except Exception as exc:
        path = committed_supply_path()
        if not os.path.exists(path):
            raise ValueError(
                f"ERS wheat history was not downloaded ({exc}) and {COMMITTED_NAME} is not in the repo"
            ) from exc
        with open(path, encoding="utf-8-sig") as handle:
            text = handle.read()
        return text, {
            "page": ERS_PAGE,
            "file_url": "https://www.ers.usda.gov/media/5709/wheat-data-all-years.zip",
            "member": "05_11_US_Supply_And_Disappearance.csv",
            "via": "committed official file",
            "dated": COMMITTED_DATED,
            "note": str(exc),
        }
