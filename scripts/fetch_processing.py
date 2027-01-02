#!/usr/bin/env python3
"""US crush and ethanol from the published files.

NASS text releases (ESMIS), the latest WASDE text, and the EIA weekly
workbooks. No API key. The previous JSON is left in place if a source fails.
"""
from __future__ import annotations

import json
import os
import re
import ssl
import sys
import urllib.error
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from http_get import get_bytes  # noqa: E402
from not_released import placeholder_reason, skip_if_unreleased  # noqa: E402
from desk_parse import (  # noqa: E402
    absorb,
    eia_changes,
    pace_vs_forecast,
    parse_fats_oils,
    parse_grain_crushings,
    parse_wasde_us,
    soy_tons_to_million_bu,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "processing.json")
ESMIS = "https://esmis.nal.usda.gov"
FATS = "fats-and-oils-oilseed-crushings-production-consumption-and-stocks"
CRUSH = "grain-crushings-and-co-products-production"
WASDE = "world-agricultural-supply-and-demand-estimates"
# EIA retired the DNAV xls files on 9 December 2026; those URLs now answer 403.
# Ethanol production and stocks are in the current WPSR workbooks.
EIA_WPSR = "https://ir.eia.gov/wpsr/psw01.2.xlsx"
EIA_PROD = EIA_WPSR
EIA_STK = EIA_WPSR
ETHANOL_STOCK_KEY = "W_EPOOXE_SAE_NUS_MBBL"
ETHANOL_PROD_KEY = "W_EPOOXE_YOP_NUS_MBBLD"


def get(url):
    return get_bytes(url, timeout=90)


def ethanol_from_wpsr(blob):
    """Published weekly ethanol production and stocks from psw01.2.xlsx."""
    from fetch_energy import levels_from_sheet

    production = levels_from_sheet(blob, "Data 2", (ETHANOL_PROD_KEY,), scale=1, decimals=0)[ETHANOL_PROD_KEY]
    stocks = levels_from_sheet(blob, "Data 1", (ETHANOL_STOCK_KEY,), scale=1, decimals=0)[ETHANOL_STOCK_KEY]
    prod_rows = [(day, value) for day, value in production]
    stk_rows = [(day, value) for day, value in stocks]
    if not prod_rows or prod_rows[-1][1] is None:
        raise ValueError("WPSR ethanol production has no latest value")
    if not stk_rows or stk_rows[-1][1] is None:
        raise ValueError("WPSR ethanol stocks has no latest value")
    return prod_rows, stk_rows


LISTING_ERRORS = (
    urllib.error.HTTPError,
    urllib.error.URLError,
    TimeoutError,
    ssl.SSLError,
    ConnectionError,
    OSError,
)


def esmis_txt(slug, name_re, limit=None):
    """Newest-first text-file URLs. Pagination stops when a page adds nothing.

    Returns (urls, complete). A later archive page that still fails after the
    usual retries does not discard links already collected. The first page
    still raises, so a refresh with no listing keeps the previous file.
    """
    found = []
    seen = set()
    for page in range(0, 30):
        try:
            html = get(f"{ESMIS}/publication/{slug}?page={page}").decode("utf-8", "replace")
        except LISTING_ERRORS as exc:
            if page == 0 or not found:
                raise
            print(
                f"  listing page {page} unreadable ({exc}); "
                "keeping the reports already found",
                flush=True,
            )
            return found, False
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
                return found, True
        if not fresh:
            break
    return found, True


def keep_saved_months(series, saved_row):
    """Fill months the unread archive pages would have supplied.

    Newly parsed months win, including a revision printed in a report that
    was read. A month already saved is kept when this refresh did not read
    the report that printed it. Nothing is estimated.
    """
    merged = {}
    for month in (saved_row or {}).get("months") or []:
        if month.get("period") and month.get("value") is not None:
            merged[month["period"]] = {"value": month["value"], "release": ""}
    merged.update(series)
    return merged


def saved_row(previous, section, label):
    rows = ((previous or {}).get(section) or {}).get("rows") or []
    for row in rows:
        if row.get("label") == label:
            return row
    return None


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
        "months": [{"period": p, "value": series[p]["value"]} for p in periods],
    }


def _pct(cur, base):
    if cur is None or base in (None, 0):
        return None
    return (cur - base) / base * 100.0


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
    previous = None
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as handle:
            previous = json.load(handle)

    print("Fats and oils", flush=True)
    fat_urls, fat_complete = esmis_txt(FATS, re.compile(r"^cafo\d{4}\.txt$"))
    if not fat_urls:
        raise SystemExit("Fats and Oils text link was not on the publication page")
    fats, fat_release, fat_url = load_reports(fat_urls, parse_fats_oils, "Fats and Oils")
    if "crush_tons" not in fats:
        raise SystemExit("Fats and Oils soybean crush table was not parsed")
    if not fat_complete and not previous:
        raise SystemExit("Fats and Oils archive listing was incomplete and no saved history exists")

    print("Grain crushings", flush=True)
    crush_urls, crush_complete = esmis_txt(CRUSH, re.compile(r"^cagc\d{4}\.txt$"))
    if not crush_urls:
        raise SystemExit("Grain Crushings text link was not on the publication page")
    grain, grain_release, grain_url = load_reports(crush_urls, parse_grain_crushings, "Grain Crushings")
    if "fuel_alcohol_kbu" not in grain:
        raise SystemExit("Grain Crushings fuel alcohol line was not parsed")
    if not crush_complete and not previous:
        raise SystemExit("Grain Crushings archive listing was incomplete and no saved history exists")

    print("WASDE", flush=True)
    wasde_urls, _wasde_complete = esmis_txt(WASDE, re.compile(r"^wasde\d{4}\.txt$"), limit=1)
    if not wasde_urls:
        raise SystemExit("WASDE text link was not on the publication page")
    wasde_blob = get(wasde_urls[0])
    skip_if_unreleased(wasde_blob, "WASDE")
    wasde_text = wasde_blob.decode("utf-8", "replace")
    wasde = parse_wasde_us(wasde_text)
    wasde["url"] = wasde_urls[0]

    print("EIA", flush=True)
    eia_release = None
    try:
        wpsr_blob = get(EIA_WPSR)
        skip_if_unreleased(wpsr_blob, "EIA ethanol")
        production, stocks = ethanol_from_wpsr(wpsr_blob)
        prod_now = eia_changes(production)
        stk_now = eia_changes(stocks)
    except Exception as exc:
        print(f"EIA ethanol not updated ({exc})", file=sys.stderr)
        kept = (previous or {}).get("ethanol")
        if not kept:
            raise
        production = [(row["week"], row["value"]) for row in kept.get("weeks") or []]
        stocks = []
        prod_now = kept.get("production")
        stk_now = kept.get("stocks")
        eia_release = kept.get("release")
        print("Previous EIA ethanol figures left in place.", file=sys.stderr)

    crush = convert_series(fats["crush_tons"], soy_tons_to_million_bu)
    oil = convert_series(fats["oil_klb"], lambda v: v / 1000.0)
    meal = convert_series(fats["meal_tons"], lambda v: v / 1000.0)
    meal_stocks = convert_series(fats.get("meal_stocks_tons") or {}, lambda v: v / 1000.0)
    oil_stocks = convert_series(fats.get("oil_stocks_klb") or {}, lambda v: v / 1000.0)
    alcohol = convert_series(grain["fuel_alcohol_kbu"], lambda v: v / 1000.0)
    if not fat_complete:
        crush = keep_saved_months(crush, saved_row(previous, "soy", "Soybeans crushed"))
        oil = keep_saved_months(oil, saved_row(previous, "soy", "Crude soybean oil"))
        oil_stocks = keep_saved_months(oil_stocks, saved_row(previous, "soy", "Crude soybean oil stocks"))
        meal = keep_saved_months(meal, saved_row(previous, "soy", "Soybean meal"))
        meal_stocks = keep_saved_months(meal_stocks, saved_row(previous, "soy", "Soybean meal stocks"))
        print("Fats and Oils archive listing was incomplete; earlier saved months were kept.", flush=True)
    if not crush_complete:
        alcohol = keep_saved_months(alcohol, saved_row(previous, "corn_alcohol", "Corn for fuel alcohol"))
        print("Grain Crushings archive listing was incomplete; earlier saved months were kept.", flush=True)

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
            "weeks": [{"week": day, "value": value} for day, value in production if value is not None],
            "stocks": stk_now,
            "implied_grind": grind if production else ((previous or {}).get("ethanol") or {}).get("implied_grind"),
            "production_unit": "thousand barrels per day",
            "stocks_unit": "thousand barrels",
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
