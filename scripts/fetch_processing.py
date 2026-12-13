#!/usr/bin/env python3
"""US crush, ethanol, and flour milling from the published files.

NASS text releases (ESMIS), the latest WASDE text, and the EIA weekly
workbooks. No API key. The previous JSON is left in place if a source fails.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone

import xlrd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from not_released import placeholder_reason, skip_if_unreleased  # noqa: E402
from desk_parse import (  # noqa: E402
    absorb,
    eia_changes,
    eia_weekly_column,
    pace_vs_forecast,
    parse_fats_oils,
    parse_flour,
    parse_grain_crushings,
    parse_wasde_us,
    soy_tons_to_million_bu,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "processing.json")
ESMIS = "https://esmis.nal.usda.gov"
FATS = "fats-and-oils-oilseed-crushings-production-consumption-and-stocks"
CRUSH = "grain-crushings-and-co-products-production"
FLOUR = "flour-milling-products"
WASDE = "world-agricultural-supply-and-demand-estimates"
EIA_PROD = "https://www.eia.gov/dnav/pet/xls/PET_PNP_WPRODE_S1_W.xls"
EIA_STK = "https://www.eia.gov/dnav/pet/xls/PET_SUM_SNDW_A_EPOOXE_SAE_MBBL_W.xls"
UA = {"User-Agent": "Mozilla/5.0", "Accept": "*/*"}


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=90) as resp:
        return resp.read()


def esmis_txt(slug, name_re, limit=None):
    """Newest-first text-file URLs. Pagination stops when a page adds nothing."""
    found = []
    seen = set()
    for page in range(0, 30):
        html = get(f"{ESMIS}/publication/{slug}?page={page}").decode("utf-8", "replace")
        hrefs = re.findall(r'href="([^"]+\.txt)"', html)
        fresh = False
        for href in hrefs:
            name = href.rsplit("/", 1)[-1]
            if not name_re.search(name) or href in seen:
                continue
            seen.add(href)
            fresh = True
            if href.startswith("/"):
                href = ESMIS + href
            found.append(href)
            if limit and len(found) >= limit:
                return found
        if not fresh:
            break
    return found


def load_reports(urls, parser, label):
    store = {}
    release = None
    url = None
    first = True
    for href in urls:
        blob = get(href)
        if first:
            skip_if_unreleased(blob, label)
            first = False
        elif placeholder_reason(blob):
            print(f"  skip unreleased {href.rsplit('/', 1)[-1]}", flush=True)
            continue
        text = blob.decode("utf-8", "replace")
        parsed = parser(text)
        if not parsed:
            print(f"  skip {href.rsplit('/', 1)[-1]}", flush=True)
            continue
        absorb(store, parsed)
        if release is None or (parsed.get("release") or "") >= release:
            release = parsed.get("release")
            url = href
        print(f"  {href.rsplit('/', 1)[-1]} {parsed.get('release')}", flush=True)
    return store, release, url


def convert_series(series, fn):
    return {
        period: {"value": fn(cell["value"]), "release": cell["release"]}
        for period, cell in series.items()
        if cell.get("value") is not None and fn(cell["value"]) is not None
    }


def row_from(series, label, unit, note, forecast, start_month):
    periods = sorted(series)
    if not periods:
        raise ValueError(f"no months for {label}")
    latest = periods[-1]
    view = pace_vs_forecast(series, latest, forecast, start_month=start_month)
    y, m = (int(p) for p in latest.split("-"))
    prior = f"{y:04d}-{m - 1:02d}" if m > 1 else f"{y - 1:04d}-12"
    year_ago = f"{y - 1:04d}-{m:02d}"

    def val(period):
        cell = series.get(period)
        return None if not cell else cell["value"]

    ly_months = []
    if view:
        # Same span one marketing year earlier.
        ly_months = [f"{int(p[:4]) - 1:04d}-{p[5:]}" for p in view["ytd_months"]]
    ytd_ly = None
    if ly_months and all(series.get(p) and series[p]["value"] is not None for p in ly_months):
        ytd_ly = sum(series[p]["value"] for p in ly_months)
    latest_v, prior_v, ago_v = val(latest), val(prior), val(year_ago)
    return {
        "label": label,
        "unit": unit,
        "unit_note": note,
        "latest_period": latest,
        "latest": latest_v,
        "prior_period": prior,
        "prior": prior_v,
        "year_ago_period": year_ago,
        "year_ago": ago_v,
        "mom_pct": _pct(latest_v, prior_v),
        "yoy_pct": _pct(latest_v, ago_v),
        "ytd": None if not view else view["ytd"],
        "ytd_ly": ytd_ly,
        "ytd_yoy_pct": _pct(None if not view else view["ytd"], ytd_ly),
        "pace": view,
    }


def _pct(cur, base):
    if cur is None or base in (None, 0):
        return None
    return (cur - base) / base * 100.0


def flour_row(series, label, unit):
    periods = sorted(series)
    if not periods:
        raise ValueError(label)
    latest = periods[-1]
    # Quarter-end months. The previous printed quarter is the prior column.
    idx = periods.index(latest)
    prior = periods[idx - 1] if idx else None
    y, m = (int(p) for p in latest.split("-"))
    year_ago = f"{y - 1:04d}-{m:02d}"

    def val(period):
        cell = series.get(period) if period else None
        return None if not cell else cell["value"]

    # June-May marketing year. April-June crosses the year, so it is not in the sum.
    my_start = y if m >= 6 else y - 1
    inside = []
    for period in periods:
        py, pm = (int(p) for p in period.split("-"))
        if pm == 6:
            continue
        if (py == my_start and pm >= 6) or (py == my_start + 1 and pm < 6):
            inside.append(period)
    ytd = sum(val(p) for p in inside) if inside and all(val(p) is not None for p in inside) else None
    ly = [f"{int(p[:4]) - 1:04d}-{p[5:]}" for p in inside]
    ytd_ly = sum(val(p) for p in ly) if ly and all(val(p) is not None for p in ly) else None
    latest_v, prior_v, ago_v = val(latest), val(prior), val(year_ago)
    return {
        "label": label,
        "unit": unit,
        "unit_note": "Quarterly, as printed. Marketing-year sum excludes the April-June quarter because it crosses 1 June.",
        "latest_period": latest,
        "latest": latest_v,
        "prior_period": prior,
        "prior": prior_v,
        "year_ago_period": year_ago,
        "year_ago": ago_v,
        "mom_pct": _pct(latest_v, prior_v),
        "yoy_pct": _pct(latest_v, ago_v),
        "ytd": ytd,
        "ytd_ly": ytd_ly,
        "ytd_yoy_pct": _pct(ytd, ytd_ly),
        "pace": None,
        "quarter": True,
    }


def _month_barrels(weekly, year, month):
    """Published daily rate applied to the days of that week which fall in the month."""
    import calendar
    from datetime import date, timedelta
    last = calendar.monthrange(year, month)[1]
    start = date(year, month, 1)
    end = date(year, month, last)
    barrels = 0.0
    used = []
    for iso, value in weekly:
        if value is None:
            continue
        week_end = date.fromisoformat(iso)
        week_start = week_end - timedelta(days=6)
        if week_end < start or week_start > end:
            continue
        days = 0
        day = week_start
        while day <= week_end:
            if start <= day <= end:
                days += 1
            day += timedelta(days=1)
        if not days:
            continue
        barrels += value * 1000 * days
        used.append(iso)
    return barrels, used


def implied_grind(weekly, nass_series):
    """Weekly corn grind implied by the latest month that has both sources."""
    periods = sorted(nass_series, reverse=True)
    for period in periods:
        y, m = (int(p) for p in period.split("-"))
        nass = nass_series[period]["value"]
        barrels, used = _month_barrels(weekly, y, m)
        if not used or nass in (None, 0) or barrels <= 0:
            continue
        bushels = nass * 1_000_000  # series is million bushels
        gal_per_bu = barrels * 42 / bushels
        latest = eia_changes(weekly)
        week_mbu = latest["value"] * 7 * 1000 * 42 / gal_per_bu / 1_000_000
        avg4 = None
        if latest["avg4"] is not None:
            avg4 = latest["avg4"] * 7 * 1000 * 42 / gal_per_bu / 1_000_000
        return {
            "gallons_per_bushel": gal_per_bu,
            "basis_month": period,
            "basis_weeks": used,
            "week_million_bu": week_mbu,
            "avg4_million_bu": avg4,
            "note": (
                "Implied. Gallons per bushel is the EIA daily production rate applied to the "
                f"days of each week that fall in {period}, divided by NASS corn consumed for "
                "fuel alcohol that month. The same factor is applied to the latest week. "
                "It is not a published corn grind."
            ),
        }
    return None


def main():
    print("Fats and oils", flush=True)
    fat_urls = esmis_txt(FATS, re.compile(r"^cafo\d{4}\.txt$"))
    fats, fat_release, fat_url = load_reports(fat_urls, parse_fats_oils, "Fats and Oils")
    if "crush_tons" not in fats:
        raise SystemExit("Fats and Oils soybean crush table was not parsed")

    print("Grain crushings", flush=True)
    crush_urls = esmis_txt(CRUSH, re.compile(r"^cagc\d{4}\.txt$"))
    grain, grain_release, grain_url = load_reports(crush_urls, parse_grain_crushings, "Grain Crushings")
    if "fuel_alcohol_kbu" not in grain:
        raise SystemExit("Grain Crushings fuel alcohol line was not parsed")

    print("Flour", flush=True)
    flour_urls = esmis_txt(FLOUR, re.compile(r"^cafl\d{4}\.txt$"), limit=12)
    flour, flour_release, flour_url = load_reports(flour_urls, parse_flour, "Flour milling")
    if "wheat_ground_kbu" not in flour:
        raise SystemExit("Flour milling all-wheat grind was not parsed")

    print("WASDE", flush=True)
    wasde_urls = esmis_txt(WASDE, re.compile(r"^wasde\d{4}\.txt$"), limit=1)
    if not wasde_urls:
        raise SystemExit("WASDE text link was not on the publication page")
    wasde_blob = get(wasde_urls[0])
    skip_if_unreleased(wasde_blob, "WASDE")
    wasde_text = wasde_blob.decode("utf-8", "replace")
    wasde = parse_wasde_us(wasde_text)
    wasde["url"] = wasde_urls[0]

    print("EIA", flush=True)
    prod_blob = get(EIA_PROD)
    stk_blob = get(EIA_STK)
    skip_if_unreleased(prod_blob, "EIA ethanol production")
    skip_if_unreleased(stk_blob, "EIA ethanol stocks")
    prod_book = xlrd.open_workbook(file_contents=prod_blob)
    stk_book = xlrd.open_workbook(file_contents=stk_blob)
    production = eia_weekly_column(prod_book, "W_EPOOXE_YOP_NUS_MBBLD")
    stocks = eia_weekly_column(stk_book, "W_EPOOXE_SAE_NUS_MBBL")
    prod_now = eia_changes(production)
    stk_now = eia_changes(stocks)
    contents = prod_book.sheet_by_index(0)
    eia_release = None
    for r in range(contents.nrows):
        if contents.cell_value(r, 1) == "Release Date:":
            eia_release = str(contents.cell_value(r, 2))
            break

    crush = convert_series(fats["crush_tons"], soy_tons_to_million_bu)
    oil = convert_series(fats["oil_klb"], lambda v: v / 1000.0)
    meal = convert_series(fats["meal_tons"], lambda v: v / 1000.0)
    meal_stocks = convert_series(fats.get("meal_stocks_tons") or {}, lambda v: v / 1000.0)
    oil_stocks = convert_series(fats.get("oil_stocks_klb") or {}, lambda v: v / 1000.0)
    alcohol = convert_series(grain["fuel_alcohol_kbu"], lambda v: v / 1000.0)
    ground = {p: {"value": c["value"] / 1000.0, "release": c["release"]} for p, c in flour["wheat_ground_kbu"].items()}
    flour_out = {p: {"value": c["value"] / 1000.0, "release": c["release"]} for p, c in flour["flour_kcwt"].items()}

    bu_note = "Million bushels. NASS prints short tons. Converted at the US 60-pound bushel."
    oil_note = "Million pounds. NASS prints 1,000 pounds."
    meal_note = "Thousand short tons. NASS prints short tons."
    alcohol_note = "Million bushels. NASS prints 1,000 bushels of corn consumed for fuel alcohol."

    soy_rows = [
        row_from(crush, "Soybeans crushed", "million bu", bu_note, wasde["crush_m_bu"], 9),
        row_from(oil, "Crude soybean oil", "million lb", oil_note, wasde["oil_m_lb"], 9),
    ]
    if oil_stocks:
        soy_rows.append(row_from(oil_stocks, "Crude soybean oil stocks", "million lb", oil_note, None, 9))
    if meal:
        soy_rows.append(row_from(meal, "Soybean meal", "1000 short tons", meal_note, wasde["meal_k_st"], 9))
    if meal_stocks:
        soy_rows.append(row_from(meal_stocks, "Soybean meal stocks", "1000 short tons", meal_note, None, 9))
    # Stocks are a level, not a flow. Year-to-date and pace do not apply.
    for item in soy_rows:
        if "stocks" in item["label"].lower():
            item["ytd"] = item["ytd_ly"] = item["ytd_yoy_pct"] = item["pace"] = None

    grind = implied_grind(production, alcohol)
    payload = {
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "soy": {
            "source": "USDA NASS Fats and Oils: Oilseed Crushings, Production, Consumption and Stocks",
            "url": fat_url,
            "release": fat_release,
            "rows": soy_rows,
        },
        "corn_alcohol": {
            "source": "USDA NASS Grain Crushings and Co-Products Production",
            "url": grain_url,
            "release": grain_release,
            "rows": [
                row_from(
                    alcohol,
                    "Corn for fuel alcohol",
                    "million bu",
                    alcohol_note,
                    wasde["ethanol_m_bu"],
                    9,
                )
            ],
        },
        "ethanol": {
            "source": "EIA Weekly Petroleum Status Report, fuel ethanol",
            "production_url": EIA_PROD,
            "stocks_url": EIA_STK,
            "release": eia_release,
            "production": prod_now,
            "stocks": stk_now,
            "implied_grind": grind,
            "production_unit": "thousand barrels per day",
            "stocks_unit": "thousand barrels",
        },
        "flour": {
            "source": "USDA NASS Flour Milling Products",
            "url": flour_url,
            "release": flour_release,
            "rows": [
                flour_row(ground, "All wheat ground", "million bu"),
                flour_row(flour_out, "Wheat flour", "million cwt"),
            ],
        },
        "wasde": wasde,
    }
    text = json.dumps(payload, indent=2)
    json.loads(text)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    print(f"wrote {OUT}", flush=True)
    soy = soy_rows[0]
    print(
        f"crush {soy['latest_period']} {soy['latest']:.1f} million bu, "
        f"implied {None if not soy['pace'] else soy['pace'].get('implied')}",
        flush=True,
    )


if __name__ == "__main__":
    main()
