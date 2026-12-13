#!/usr/bin/env python3
"""Trend yield, and a condition adjustment where the history is published.

Every model figure is labelled. A missing input stays absent.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import sys
import zipfile
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from desk_parse import (  # noqa: E402
    linear_trend,
    parse_progress_report,
    parse_track_yields,
    parse_wasde_us,
    predict,
)
from fetch_processing import esmis_txt, get  # noqa: E402
from not_released import skip_if_unreleased  # noqa: E402
from prairie_reports import hover_text, national_production_1000mt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "yield_model.json")
PROGRESS = os.path.join(ROOT, "data", "crop_progress.json")
SD = os.path.join(ROOT, "data", "sd.json")
# Canola, 50 lb bushel. 1 t/ha = 2204.62 / 50 / 2.47105 bushels per acre.
CANOLA_LB_PER_T = 2204.62
CANOLA_LB_PER_BU = 50
CANOLA_ACRES_PER_HA = 2.47105
CANOLA_BU_PER_T_HA = CANOLA_LB_PER_T / CANOLA_LB_PER_BU / CANOLA_ACRES_PER_HA
ESMIS = "https://esmis.nal.usda.gov"
STATCAN = "https://www150.statcan.gc.ca/n1/tbl/csv/32100359-eng.zip"
TRACK = "historical-track-record-crop-production"


def _row(commodity, country, unit, trend, trend_kind, trend_source, trend_fit,
         model_yield, fit, official, official_source, area, area_unit, prod_unit):
    diff = None
    if model_yield is not None and official is not None:
        diff = model_yield - official
    elif trend is not None and official is not None and model_yield is None:
        diff = trend - official
    base = model_yield if model_yield is not None else trend
    production = None
    if base is not None and area is not None:
        production = base * area
    return {
        "commodity": commodity,
        "country": country,
        "unit": unit,
        "trend_yield": None if trend is None else round(trend, 2),
        "trend_kind": trend_kind,
        "trend_source": trend_source,
        "trend_fit": trend_fit,
        "model_yield": None if model_yield is None else round(model_yield, 2),
        "model": True,
        "fit": fit,
        "official_yield": official,
        "official_source": official_source,
        "difference": None if diff is None else round(diff, 2),
        "harvested_area": area,
        "area_unit": area_unit,
        "implied_production": None if production is None else round(production, 1),
        "production_unit": prod_unit,
        "production_basis": "model yield" if model_yield is not None else "trend yield",
    }


def _fit_note(fit):
    if not fit:
        return None
    return {
        "n": fit["n"],
        "r2": None if fit["r2"] is None else round(fit["r2"], 3),
        "slope": round(fit["slope"], 4),
        "from_year": int(fit["x0"]),
        "to_year": int(fit["x1"]),
    }


def _fit(points, min_n):
    """Same ordinary least squares as the long trend, with its own minimum."""
    clean = [(float(x), float(y)) for x, y in points if x is not None and y is not None]
    if len(clean) < min_n:
        return None
    return linear_trend(clean) if len(clean) >= 10 else _short_fit(clean)


def _short_fit(clean):
    n = len(clean)
    xs = [p[0] for p in clean]
    ys = [p[1] for p in clean]
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return None
    sxy = sum((x - mx) * (y - my) for x, y in clean)
    slope = sxy / sxx
    intercept = my - slope * mx
    sst = sum((y - my) ** 2 for y in ys)
    sse = sum((y - (intercept + slope * x)) ** 2 for x, y in clean)
    return {
        "n": n, "slope": slope, "intercept": intercept,
        "r2": None if sst == 0 else 1 - sse / sst,
        "x0": min(xs), "x1": max(xs),
    }


def condition_adjustment(history, current_ge):
    """history: list of (year, ge, final_yield). Deviation is from a linear yield trend."""
    if current_ge is None or len(history) < 7:
        return None, None
    trend = _fit([(y, yl) for y, _ge, yl in history], 7)
    if not trend:
        return None, None
    pairs = []
    for year, ge, yl in history:
        if ge is None:
            continue
        dev = yl - predict(trend, year)
        pairs.append((ge, dev))
    fit = _fit(pairs, 7)
    if not fit or fit["n"] < 7:
        return None, None
    return predict(fit, current_ge), {
        "n": fit["n"],
        "r2": None if fit["r2"] is None else round(fit["r2"], 3),
        "slope_bu_per_point": round(fit["slope"], 3),
        "method": (
            "Linear fit of published good-to-excellent at the same week against "
            "the yield's deviation from a 20-year linear trend. The adjustment is "
            "added to the trend base."
        ),
    }


def us_block(text, wasde, may):
    rows = []
    official_src = f"WASDE-{wasde['wasde']} {wasde.get('month') or ''} {wasde.get('year') or ''}".strip()
    specs = [
        ("Corn", "corn", "corn_yield_bu", "corn_area_m_ac", may.get("corn_bu") if may else None),
        ("Soybeans", "soybeans", "soy_yield_bu", "soy_area_m_ac", may.get("soy_bu") if may else None),
        ("Wheat", "wheat", None, None, None),
    ]
    # Wheat official yield is not in the corn/soy parser. Leave it to the track trend only
    # unless the WASDE text is handled below.
    for commodity, crop, yield_key, area_key, wa in specs:
        series = parse_track_yields(text, crop)
        years = sorted(y for y in series if y <= 2025)
        tail = years[-20:]
        fit = linear_trend([(y, series[y]["yield_bu"]) for y in tail])
        linear = predict(fit, (wasde.get("year") or tail[-1] + 1))
        if wa is not None:
            trend, kind, source = wa, "usda_weather_adjusted", (
                f"WASDE-{may['wasde']} May {may['year']}, the published weather-adjusted trend"
            )
        else:
            trend, kind, source = linear, "linear_trend", (
                f"Linear trend on NASS track-record yields {int(fit['x0'])}–{int(fit['x1'])}"
            )
        official = wasde.get(yield_key) if yield_key else None
        area = wasde.get(area_key) if area_key else None
        rows.append(_row(
            commodity, "United States", "bu/acre", trend, kind, source, _fit_note(fit),
            None, None, official, official_src if official is not None else None,
            area, "million acres" if area is not None else None,
            "million bushels" if area is not None else None,
        ))
    return rows, series_by_crop(text)


def series_by_crop(text):
    out = {}
    for crop in ("corn", "soybeans", "wheat"):
        out[crop] = parse_track_yields(text, crop)
    return out


def apply_condition(rows, series, ratings):
    """ratings: crop -> list of (year, ge)."""
    key = {"Corn": "corn", "Soybeans": "soybeans", "Wheat": "wheat"}
    for row in rows:
        crop = key.get(row["commodity"])
        hist_ratings = ratings.get(crop) or []
        if not hist_ratings or row["country"] != "United States":
            continue
        published = series.get(crop) or {}
        history = []
        for year, ge in hist_ratings:
            cell = published.get(year)
            if cell and ge is not None:
                history.append((year, ge, cell["yield_bu"]))
        current = next((ge for year, ge in hist_ratings if year == (datetime.now(timezone.utc).year)), None)
        # The current rating is passed separately on the row via ratings meta.
        adj, fit = condition_adjustment(history, ratings.get("_current", {}).get(crop))
        if adj is None or row["trend_yield"] is None:
            continue
        row["model_yield"] = round(row["trend_yield"] + adj, 2)
        row["fit"] = fit
        if row["official_yield"] is not None:
            row["difference"] = round(row["model_yield"] - row["official_yield"], 2)
        if row["harvested_area"] is not None:
            row["implied_production"] = round(row["model_yield"] * row["harvested_area"], 1)
            row["production_basis"] = "model yield"
    return rows


def current_ratings():
    if not os.path.exists(PROGRESS):
        return {}
    data = json.load(open(PROGRESS))
    out = {}
    for origin in data.get("origins") or []:
        if origin.get("origin") != "United States":
            continue
        for row in origin.get("rows") or []:
            if row.get("item") != "Good to excellent" or row.get("current") is None:
                continue
            crop = {"Corn": "corn", "Soybeans": "soybeans", "Wheat": "wheat"}.get(row["crop"])
            if crop and crop not in out:
                out[crop] = {"value": row["current"], "week": row.get("week")}
    return out


def same_week_history(target_week, pages=80, downloads=28):
    """Good-to-excellent near the same calendar week in earlier Crop Progress files."""
    if not target_week:
        return {}
    target = datetime.strptime(target_week, "%Y-%m-%d").date()
    if not hasattr(same_week_history, "urls"):
        same_week_history.urls = esmis_txt("crop-progress", re.compile(r"^prog\d+\.txt$"), limit=pages * 8)
    urls = same_week_history.urls
    by_year = {}
    for url in urls:
        m = re.search(r"prog(\d+)(\d{2})\.txt", url)
        if not m:
            continue
        year = 2000 + int(m.group(2))
        if year >= target.year or year < target.year - 20:
            continue
        by_year.setdefault(year, []).append((int(m.group(1)), url))
    found = {crop: [] for crop in ("corn", "soybeans", "wheat")}
    got = 0
    for year in sorted(by_year, reverse=True):
        if got >= downloads:
            break
        # Try the report numbers nearest the middle of the list first is wasteful.
        # One file per year: the highest report number at or below 45, a fall report.
        choices = sorted(by_year[year], key=lambda item: abs(item[0] - 40))
        parsed = None
        for _num, url in choices[:3]:
            if got >= downloads:
                break
            try:
                text = get(url).decode("utf-8", "replace")
            except Exception:
                continue
            got += 1
            parsed = parse_progress_report(text)
            weeks = [c.get("week") for c in parsed["conditions"] if c.get("week")]
            if any(abs((datetime.strptime(w, "%Y-%m-%d").date() - target.replace(year=datetime.strptime(w, "%Y-%m-%d").year)).days) <= 10 for w in weeks):
                break
            parsed = None
        if not parsed:
            continue
        for cond in parsed["conditions"]:
            if not cond.get("week") or cond.get("good_excellent") is None:
                continue
            day = datetime.strptime(cond["week"], "%Y-%m-%d").date()
            try:
                shifted = target.replace(year=day.year)
            except ValueError:
                shifted = target.replace(year=day.year, day=28)
            if abs((day - shifted).days) > 10:
                continue
            crop = {
                "Corn": "corn", "Soybean": "soybeans", "Soybeans": "soybeans",
                "Winter Wheat": "wheat", "Wheat": "wheat",
            }.get(cond["crop"])
            if crop:
                found[crop].append((year, cond["good_excellent"]))
    print("  ratings", {k: len(v) for k, v in found.items()}, flush=True)
    return found


def canola_bushels(rec):
    """Bushels per acre for one Canada year.

    StatCan's printed bushels per acre are used as published. A year that
    prints only tonnes per hectare is converted, and the source tonnes come
    back with the flag so the hover can say so.
    """
    if not isinstance(rec, dict):
        return None, False, None
    if rec.get("src") == "StatsCan" and rec.get("bu_ac") is not None:
        return float(rec["bu_ac"]), False, None
    if rec.get("t_ha") is not None:
        tonnes = float(rec["t_ha"])
        return tonnes * CANOLA_BU_PER_T_HA, True, tonnes
    return None, False, None


def canada_row():
    if not os.path.exists(SD):
        return None
    sd = json.load(open(SD))
    canola = (sd.get("crops") or {}).get("canola") or {}
    years = canola.get("years") or {}
    points = []
    for label, rec in years.items():
        if not isinstance(rec, dict) or rec.get("src") != "StatsCan":
            continue
        kg = rec.get("kg_ha")
        if kg is None:
            continue
        points.append((int(label[:4]), kg / 1000.0))
    points = sorted(points)[-20:]
    fit = linear_trend(points)
    if not fit:
        return None
    fc = canola.get("forecast_year")
    rec = years.get(fc) if fc else None
    official, official_converted, official_t_ha = canola_bushels(rec or {})
    trend_t = predict(fit, int(fc[:4]) if fc else int(fit["x1"]) + 1)
    trend_bu = None if trend_t is None else trend_t * CANOLA_BU_PER_T_HA
    area = None
    area_source = None
    if isinstance(rec, dict):
        if rec.get("src") == "StatsCan" and rec.get("ac_harv") is not None:
            area = float(rec["ac_harv"])
            area_source = "Harvested area, thousand acres, Statistics Canada 32-10-0359."
        elif rec.get("ha_harv") is not None:
            area = float(rec["ha_harv"]) * CANOLA_ACRES_PER_HA
            area_source = f"Converted from {float(rec['ha_harv']):g} thousand hectares."
    production = None
    if trend_t is not None and isinstance(rec, dict) and rec.get("ha_harv") is not None:
        production = trend_t * float(rec["ha_harv"])
    elif trend_bu is not None and area is not None:
        production = trend_bu * area / CANOLA_BU_PER_T_HA
    if official_converted and official_t_ha is not None:
        official_source = f"AAFC Outlook {sd.get('aafc', {}).get('date') or ''}".strip()
    elif official is not None:
        official_source = "Average yield, bushels per acre, Statistics Canada 32-10-0359"
    else:
        official_source = None
    row = _row(
        "Rapeseed/Canola", "Canada", "bu/acre", trend_bu, "linear_trend",
        (
            f"Linear trend on StatCan yields {int(fit['x0'])}–{int(fit['x1'])}, "
            "kilograms per hectare divided by 1,000. The fit is on tonnes per hectare."
        ),
        _fit_note(fit), None, None, None if official is None else round(official, 2),
        official_source,
        None if area is None else round(area, 1),
        "thousand acres" if area is not None else None,
        "thousand tonnes" if production is not None else None,
    )
    row["trend_t_ha"] = None if trend_t is None else round(trend_t, 2)
    row["official_t_ha"] = None if official_t_ha is None else round(official_t_ha, 2)
    row["official_converted"] = bool(official_converted and official is not None)
    row["yield_bu_ac"] = row["trend_yield"]
    row["yield_basis"] = "trend"
    row["source"] = "Trend yield. No crop-report yield was available."
    row["year"] = fc
    row["area_source"] = area_source
    if production is not None:
        row["implied_production"] = round(production, 1)
        row["production_1000mt"] = row["implied_production"]
    return _apply_prairie(row)


def _apply_prairie(row):
    path = os.path.join(ROOT, "data", "prairie_crop_reports.json")
    if not os.path.exists(path):
        return row
    canola = (json.load(open(path)).get("canola") or {})
    report = canola.get("yield_bu_ac")
    area = row.get("harvested_area")
    prod = national_production_1000mt(area, report)
    note = hover_text(canola.get("provinces") or {}, {
        "weights": canola.get("weights") or [],
        "area_year": canola.get("area_year"),
        "yield_bu_ac": report,
        "missing": canola.get("missing") or [],
        "national_thousand_acres": area,
        "production_1000mt": prod,
    })
    weights = []
    for item in canola.get("weights") or []:
        if not isinstance(item, dict) or item.get("yield_bu_ac") is None or item.get("weight") is None:
            continue
        weights.append({
            "name": item.get("name"),
            "yield_bu_ac": item.get("yield_bu_ac"),
            "pct": round(float(item["weight"]) * 100, 1),
        })
    row["crop_report_yield_bu_ac"] = report
    row["crop_report_production_1000mt"] = prod
    row["crop_report_weights"] = weights
    row["crop_report_note"] = note
    row["crop_reports"] = (canola.get("provinces") or {})
    if report is None:
        return row
    row["yield_bu_ac"] = report
    row["yield_basis"] = "crop reports"
    row["source"] = note
    return row


def main():
    print("Track records", flush=True)
    urls = esmis_txt(TRACK, re.compile(r"^croptr\d+\.txt$"), limit=1)
    if not urls:
        raise SystemExit("NASS track record was not listed")
    blob = get(urls[0])
    skip_if_unreleased(blob, "NASS track record")
    text = blob.decode("utf-8", "replace")

    print("WASDE", flush=True)
    wasde_urls = esmis_txt("world-agricultural-supply-and-demand-estimates", re.compile(r"^wasde\d{4}\.txt$"), limit=8)
    latest = get(wasde_urls[0])
    skip_if_unreleased(latest, "WASDE")
    wasde = parse_wasde_us(latest.decode("utf-8", "replace"))
    may = None
    year = wasde.get("year")
    if year:
        code = f"wasde05{str(year)[-2:]}"
        may_re = re.compile(rf"{code}(?:v\d+)?\.txt$")
        may_url = next((u for u in wasde_urls if may_re.search(u)), None)
        if may_url is None:
            more = esmis_txt("world-agricultural-supply-and-demand-estimates", re.compile(r"wasde05\d{2}(?:v\d+)?\.txt$"), limit=5)
            may_url = next((u for u in more if may_re.search(u)), None)
        if may_url:
            may_text = get(may_url).decode("utf-8", "replace")
            pdf_url = re.sub(r"\.txt$", ".pdf", may_url)
            try:
                import io
                import pdfplumber
                pdf_blob = get(pdf_url)
                with pdfplumber.open(io.BytesIO(pdf_blob)) as pdf:
                    pdf_text = "\n".join((page.extract_text() or "") for page in pdf.pages)
            except Exception as exc:
                pdf_text = ""
                print("  May PDF unread:", exc, flush=True)
            flat = re.sub(r"\s+", " ", pdf_text)
            parsed_may = parse_wasde_us(may_text)
            if parsed_may.get("month") == "May" and re.search(r"weather-?\s*adjusted trend", flat, re.I):
                may = {
                    "wasde": parsed_may["wasde"],
                    "year": parsed_may["year"],
                    "corn_bu": parsed_may["corn_yield_bu"],
                    "soy_bu": parsed_may["soy_yield_bu"],
                }
            print("  May trend", may, flush=True)

    rows, series = us_block(text, wasde, may)
    current = current_ratings()
    history = {crop: [] for crop in ("corn", "soybeans", "wheat")}
    for crop, info in current.items():
        week = info.get("week")
        print("Condition history", crop, week, flush=True)
        if not week:
            continue
        try:
            part = same_week_history(week)
        except Exception as exc:
            print("  history skipped:", exc, flush=True)
            continue
        history[crop] = part.get(crop) or []
    history["_current"] = {crop: info["value"] for crop, info in current.items()}
    apply_condition(rows, series, history)
    for row in rows:
        crop = {"Corn": "corn", "Soybeans": "soybeans", "Wheat": "wheat"}.get(row["commodity"])
        info = current.get(crop or "")
        if info:
            row["current_good_excellent"] = info["value"]
            row["condition_week"] = info["week"]

    canada = canada_row()
    if canada:
        rows.append(canada)
    payload = {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "model": True,
        "note": (
            "The official yield is the department's latest published figure. "
            "A condition adjustment is included only when at least 7 same-week ratings "
            "could be read from NASS Crop Progress. The fit count and R-squared are on the row."
        ),
        "rows": rows,
    }
    raw = json.dumps(payload, indent=2)
    json.loads(raw)
    with open(OUT, "w", encoding="utf-8") as handle:
        handle.write(raw + "\n")
    print(f"wrote {OUT}", flush=True)
    for row in rows:
        print(
            row["commodity"], row["country"], "trend", row["trend_yield"],
            "model", row["model_yield"], "official", row["official_yield"],
            flush=True,
        )


if __name__ == "__main__":
    main()
