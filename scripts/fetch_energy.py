#!/usr/bin/env python3
"""EIA weekly stocks. Levels and 5-year comparisons are the published ones.

Petroleum 5-year averages are the same-week mean of EIA's weekly levels.
On 9 December 2026 EIA retired the legacy WPSR csv and xls files. Stocks now
come from psw01.2.xlsx and psw02.2.xlsx, in published thousand barrels, stored
here as million barrels. Natural gas uses the WNGSR published 5-year average.
The weekly average, minimum, and maximum drawn on the gas chart come from
ngsstats.xls when that file's figure for the latest week matches the published
average.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import os
import sys

import xlrd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from http_get import get_bytes  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "energy.json")

# Legacy table1.csv, table4.csv, and psw04.xls now answer 403. EIA's crosswalk
# maps those series onto these workbooks.
STOCKS_XLSX = "https://ir.eia.gov/wpsr/psw01.2.xlsx"
CUSHING_XLSX = "https://ir.eia.gov/wpsr/psw02.2.xlsx"
STOCK_KEYS = ("WCESTUS1", "WGTSTUS1", "WDISTUS1")
CUSHING_KEY = "W_EPC0_SAX_YCUOK_MBBL"
# Same weekly series the ethanol panel used. Stocks are in psw01.2;
# production is in psw01.2 and again in psw02.2. Both stay in published
# thousand barrels (per day for production), not million barrels.
ETHANOL_STOCK_KEY = "W_EPOOXE_SAE_NUS_MBBL"
ETHANOL_PROD_KEY = "W_EPOOXE_YOP_NUS_MBBLD"
WNGSR = "https://ir.eia.gov/ngs/wngsr.json"
NG_HIST = "https://www.eia.gov/dnav/ng/xls/NG_STOR_WKLY_S1_W.xls"
NG_STATS = "https://ir.eia.gov/ngs/ngsstats.xls"


def get(url):
    return get_bytes(url, timeout=90)


def fnum(raw):
    if raw is None:
        return None
    s = str(raw).strip().replace(",", "")
    if s in ("", "–", "-", "NA"):
        return None
    return float(s)


def rows_csv(blob):
    try:
        text = blob.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = blob.decode("cp1252")
    return list(csv.reader(io.StringIO(text)))


def find_row(rows, label):
    for r in rows:
        if r and r[0].strip() == label:
            return r
    return None


def _check_change(label, value, week_ago, change):
    if None in (value, week_ago, change):
        raise ValueError(f"blank published cell in {label!r}")
    if abs((value - week_ago) - change) > 0.002:
        raise ValueError(f"{label} week change {change} does not match {value} minus {week_ago}")


def petroleum_from_table1(row):
    """Table 1: current, week ago, difference, week pct, year ago, difference, year pct."""
    if row is None or len(row) < 8:
        raise ValueError("WPSR Table 1 row missing published columns")
    value, week_ago, change = fnum(row[1]), fnum(row[2]), fnum(row[3])
    year_ago, yoy, yoy_pct = fnum(row[5]), fnum(row[6]), fnum(row[7])
    _check_change(row[0], value, week_ago, change)
    if None in (year_ago, yoy, yoy_pct):
        raise ValueError(f"blank year-ago cell in {row[0]!r}")
    return {
        "value": value, "week_ago": week_ago, "change": change,
        "year_ago": year_ago, "year_ago_change": yoy, "year_ago_pct": yoy_pct,
        "avg5": None, "vs_avg5": None, "vs_avg5_pct": None, "decimals": 3,
    }


def petroleum_from_table4(row):
    """Table 4: current, week ago, difference, year ago, year pct, two-years ago, pct."""
    if row is None or len(row) < 6:
        raise ValueError("WPSR Table 4 row missing published columns")
    value, week_ago, change = fnum(row[1]), fnum(row[2]), fnum(row[3])
    year_ago, yoy_pct = fnum(row[4]), fnum(row[5])
    _check_change(row[0], value, week_ago, change)
    if None in (year_ago, yoy_pct):
        raise ValueError(f"blank year-ago cell in {row[0]!r}")
    return {
        "value": value, "week_ago": week_ago, "change": change,
        "year_ago": year_ago, "year_ago_change": None, "year_ago_pct": yoy_pct,
        "avg5": None, "vs_avg5": None, "vs_avg5_pct": None, "decimals": 3,
    }


def levels_from_sheet(blob, sheet, sourcekeys, scale=1000.0, decimals=3):
    """Weekly levels from a WPSR xlsx tab.

    Petroleum stocks are published in thousand barrels and stored as million
    barrels (scale 1000). Fuel ethanol stays in the published thousand barrels
    or thousand barrels per day (scale 1).
    """
    from openpyxl import load_workbook
    book = load_workbook(io.BytesIO(blob), read_only=True, data_only=True)
    try:
        sh = book[sheet]
        rows = sh.iter_rows(values_only=True)
        next(rows)
        header = next(rows)
        index = {name: i for i, name in enumerate(header) if name in sourcekeys}
        missing = [key for key in sourcekeys if key not in index]
        if missing:
            raise ValueError(f"{sheet} is missing {', '.join(missing)}")
        next(rows)
        out = {key: [] for key in sourcekeys}
        for row in rows:
            if not row or row[0] is None:
                continue
            day = row[0]
            if isinstance(day, dt.datetime):
                day = day.date()
            elif hasattr(day, "isoformat") and not isinstance(day, str):
                pass
            else:
                continue
            iso = day.isoformat()
            for key, col in index.items():
                val = row[col] if col < len(row) else None
                if isinstance(val, (int, float)):
                    out[key].append([iso, round(float(val) / scale, decimals)])
    finally:
        book.close()
    for key, series in out.items():
        if len(series) < 200:
            raise ValueError(f"{key} history is too short ({len(series)})")
    return out


def year_ago_point(history, period):
    """The published week nearest 52 weeks (364 days) before period."""
    target = dt.date.fromisoformat(period) - dt.timedelta(days=364)
    best = None
    for day, val in history:
        delta = abs((dt.date.fromisoformat(day) - target).days)
        if best is None or delta < best[0]:
            best = (delta, day, val)
    if best is None or best[0] > 6:
        raise ValueError(f"no published week within 6 days of {target.isoformat()}")
    return best[1], best[2]


def published_snapshot(history, decimals=3):
    """Current, previous week, and year-ago levels, all published weekly stocks."""
    period, value = history[-1]
    week_ago = history[-2][1]
    change = round(value - week_ago, decimals)
    _day, year_ago = year_ago_point(history, period)
    yoy = round(value - year_ago, decimals)
    yoy_pct = round(yoy / year_ago * 100, 1)
    return {
        "value": value, "week_ago": week_ago, "change": change,
        "year_ago": year_ago, "year_ago_change": yoy, "year_ago_pct": yoy_pct,
        "avg5": None, "vs_avg5": None, "vs_avg5_pct": None, "decimals": decimals,
        "period": period,
    }


def history_from_psw(blob):
    book = xlrd.open_workbook(file_contents=blob)
    sh = book.sheet_by_name("Data 1")
    keys = [sh.cell_value(1, c) for c in range(sh.ncols)]
    want = {
        "WCESTUS1": "crude_stocks",
        "W_EPC0_SAX_YCUOK_MBBL": "cushing",
        "WGTSTUS1": "gas_stocks",
        "WDISTUS1": "dist_stocks",
    }
    cols = {want[k]: keys.index(k) for k in want}
    out = {k: [] for k in want.values()}
    for r in range(3, sh.nrows):
        serial = sh.cell_value(r, 0)
        if not isinstance(serial, (int, float)) or serial < 20000:
            continue
        day = xlrd.xldate_as_datetime(serial, book.datemode).date().isoformat()
        for key, col in cols.items():
            v = sh.cell_value(r, col)
            if isinstance(v, (int, float)) and v != "":
                out[key].append([day, round(v / 1000.0, 3)])
    for key, series in out.items():
        if len(series) < 200:
            raise ValueError(f"psw04 history for {key} is too short ({len(series)})")
    return out


def ng_from_json(blob):
    try:
        text = blob.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = blob.decode("cp1252")
    data = json.loads(text)
    series = next(s for s in data["series"] if s.get("name") == "total lower 48 states")
    calc = series["calculated"]
    points = {p[0]: p[1] for p in series["data"]}
    current = data["current_week"]
    week_ago = data["week_ago"]
    year_ago = data["year_ago"]
    value = points[current]
    prev = points[week_ago]
    ya = points[year_ago]
    change = calc["net_change"]
    avg5 = calc["5yr-avg"]
    pct = calc["pct-chg_5yr-avg"]
    yoy_pct = calc["pct-change_yrago"]
    if not isinstance(avg5, int) or not isinstance(value, int):
        raise ValueError("WNGSR stocks or 5-year average was not an integer as published")
    if change != value - prev:
        raise ValueError(f"WNGSR net change {change} != {value} - {prev}")
    return {
        "period": current,
        "release": str(data.get("release_date") or "")[:10],
        "week_ago_period": week_ago,
        "value": value, "week_ago": prev, "change": change,
        "year_ago": ya, "year_ago_change": value - ya, "year_ago_pct": yoy_pct,
        "avg5": avg5, "vs_avg5": value - avg5, "vs_avg5_pct": pct,
        "avg5_label": data.get("5yr_avg"),
        "decimals": 0,
    }


def same_week_avg5(history, period_iso):
    """Mean of the same ISO week in the five prior calendar years. None if a year is missing."""
    target = dt.date.fromisoformat(period_iso)
    week = target.isocalendar().week
    by_year = {}
    for day, val in history:
        d = dt.date.fromisoformat(day)
        if d.isocalendar().week == week and target.year - 5 <= d.year <= target.year - 1:
            by_year[d.year] = val
    years = range(target.year - 5, target.year)
    if any(y not in by_year for y in years):
        return None
    return sum(by_year[y] for y in years) / 5


def ng_published_band(blob):
    """Weekly 5-year average, minimum, and maximum EIA publishes in ngsstats.xls.

    Each point is [date, average, minimum, maximum, year-ago], Lower 48, Bcf.
    """
    book = xlrd.open_workbook(file_contents=blob)
    named = []
    for name in book.sheet_names():
        year = None
        for token in name.replace("(", " ").split():
            if token.isdigit() and len(token) == 4:
                year = int(token)
                break
        if year and name.lower().strip().startswith("ngsstats"):
            named.append((year, name))
    if not named:
        raise ValueError("ngsstats workbook has no yearly sheet")
    sh = book.sheet_by_name(max(named)[1])
    headers = [str(sh.cell_value(2, c)).lower() for c in range(sh.ncols)]
    totals = [i for i, h in enumerate(headers) if "total lower" in h]
    if len(totals) < 4:
        raise ValueError(f"ngsstats total columns were {totals}")
    avg_c, max_c, min_c, ya_c = totals[:4]
    out = []
    for r in range(3, sh.nrows):
        raw = sh.cell_value(r, 0)
        if not isinstance(raw, (int, float)) or raw < 20000:
            continue
        day = xlrd.xldate_as_datetime(raw, book.datemode).date().isoformat()

        def num(col, row=r):
            v = sh.cell_value(row, col)
            return None if not isinstance(v, (int, float)) else int(round(v))

        avg, mn, mx, ya = num(avg_c), num(min_c), num(max_c), num(ya_c)
        if None in (avg, mn, mx) or mn > avg or avg > mx:
            continue
        out.append([day, avg, mn, mx, ya])
    if len(out) < 40:
        raise ValueError(f"ngsstats band is too short ({len(out)})")
    return out


def ng_history(blob):
    """Lower 48 working gas from EIA's weekly storage workbook. No average is stored in the file."""
    book = xlrd.open_workbook(file_contents=blob)
    sh = book.sheet_by_name("Data 1") if "Data 1" in book.sheet_names() else book.sheet_by_index(0)
    out = []
    for r in range(sh.nrows):
        d = sh.cell_value(r, 0)
        v = sh.cell_value(r, 1) if sh.ncols > 1 else None
        if isinstance(d, (int, float)) and d > 20000 and isinstance(v, (int, float)):
            day = xlrd.xldate_as_datetime(d, book.datemode).date()
            out.append([day.isoformat(), int(round(v))])
    if len(out) < 200:
        raise ValueError(f"natural gas history is too short ({len(out)})")
    return out


def main():
    previous = {}
    if os.path.exists(OUT):
        with open(OUT) as f:
            previous = {s["key"]: s for s in json.load(f).get("series", [])}
    failures = []
    try:
        stocks_blob = get(STOCKS_XLSX)
        stocks = levels_from_sheet(stocks_blob, "Data 1", STOCK_KEYS)
        ethanol_stocks = levels_from_sheet(stocks_blob, "Data 1", (ETHANOL_STOCK_KEY,), scale=1, decimals=0)
        ethanol_prod = levels_from_sheet(stocks_blob, "Data 2", (ETHANOL_PROD_KEY,), scale=1, decimals=0)
        cushing = levels_from_sheet(get(CUSHING_XLSX), "Data 6", (CUSHING_KEY,))
        hist = {
            "crude_stocks": stocks["WCESTUS1"],
            "gas_stocks": stocks["WGTSTUS1"],
            "dist_stocks": stocks["WDISTUS1"],
            "cushing": cushing[CUSHING_KEY],
            "ethanol_prod": ethanol_prod[ETHANOL_PROD_KEY],
            "ethanol_stocks": ethanol_stocks[ETHANOL_STOCK_KEY],
        }
        specs = [
            ("crude_stocks", "Crude (ex-SPR)", "million barrels", "WPSR psw01.2", STOCKS_XLSX, 3),
            ("gas_stocks", "Gasoline", "million barrels", "WPSR psw01.2", STOCKS_XLSX, 3),
            ("dist_stocks", "Distillate", "million barrels", "WPSR psw01.2", STOCKS_XLSX, 3),
            ("cushing", "Crude (Cushing)", "million barrels", "WPSR psw02.2", CUSHING_XLSX, 3),
            ("ethanol_prod", "Fuel ethanol production (kb/d)", "thousand barrels per day", "WPSR psw01.2", STOCKS_XLSX, 0),
            ("ethanol_stocks", "Fuel ethanol stocks (kb)", "thousand barrels", "WPSR psw01.2", STOCKS_XLSX, 0),
        ]
        series = []
        for key, label, unit, table, url, decimals in specs:
            rec = published_snapshot(hist[key], decimals)
            period_iso = rec.pop("period")
            hist_rows = hist[key][-520:]
            avg5 = same_week_avg5(hist_rows, period_iso)
            if avg5 is None:
                raise ValueError(f"{key} same-week 5-year average could not be formed")
            avg5 = round(avg5, decimals)
            rec = dict(rec)
            rec["avg5"] = avg5
            rec["vs_avg5"] = round(rec["value"] - avg5, decimals)
            rec["vs_avg5_pct"] = round((rec["value"] - avg5) / avg5 * 100, 1)
            rec["avg5_basis"] = "computed from EIA weekly levels"
            series.append({
                "key": key, "label": label, "unit": unit, "period": period_iso,
                "source": table, "source_url": url, "ok": True, "error": None,
                "history": hist_rows, "forward": [],
                **rec,
            })
        ng_blob = get(WNGSR)
        ng = ng_from_json(ng_blob)
        try:
            ngh = ng_history(get(NG_HIST))
        except Exception as e:
            ngh = []
            print(f"NG history file not used ({e})", file=sys.stderr)
        if not ngh:
            kept = (previous.get("ng_storage") or {}).get("history") or []
            if kept:
                ngh = [list(row) for row in kept]
                print("NG history kept from the previous saved file", file=sys.stderr)
        if ngh and ng["period"] not in {row[0] for row in ngh}:
            ngh.append([ng["period"], ng["value"]])
        elif ngh and ngh[-1][0] == ng["period"] and ngh[-1][1] != ng["value"]:
            raise ValueError(f"NG history {ngh[-1]} != WNGSR {ng['value']}")
        if len(ngh) < 200:
            raise ValueError(f"natural gas history is too short ({len(ngh)})")
        ng["avg5_computed"] = None if not ngh else (
            None if same_week_avg5(ngh, ng["period"]) is None else round(same_week_avg5(ngh, ng["period"]))
        )
        ng["avg5_basis"] = "WNGSR published 5-year average"
        ng["published_band"] = None
        ng["band_basis"] = None
        try:
            band = ng_published_band(get(NG_STATS))
            hit = next((p for p in band if p[0] == ng["period"]), None)
            if hit and hit[1] == ng["avg5"]:
                ng["published_band"] = band
                ng["band_basis"] = "WNGSR published 5-year average and range"
            else:
                got = None if hit is None else hit[1]
                print(f"NG published band not used (week {ng['period']} file avg {got}, WNGSR {ng['avg5']})", file=sys.stderr)
        except Exception as e:
            print(f"NG published band not used ({e})", file=sys.stderr)
        series.append({
            "key": "ng_storage", "label": "Natural gas (Lower 48)", "unit": "Bcf",
            "source": "WNGSR", "source_url": "https://ir.eia.gov/ngs/wngsr.html",
            "ok": True, "error": None, "history": ngh, "forward": [],
            **ng,
        })
    except Exception as e:
        failures.append(str(e))
        print(f"FAIL energy {e}", file=sys.stderr)
        if not previous:
            sys.exit(1)
        series = list(previous.values())
        for s in series:
            s["ok"] = False
            s["error"] = failures[0]

    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    for s in series:
        s["checked_at"] = now
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w") as f:
        json.dump({
            "generated_at": now,
            "source": "U.S. Energy Information Administration",
            "note": "Natural gas 5-year average is the WNGSR published figure. Petroleum and fuel ethanol 5-year averages are the same-week mean of the five prior years of EIA weekly levels.",
            "series": series,
        }, f, indent=1)
        f.write("\n")
    os.replace(tmp, OUT)
    for s in series:
        if s.get("ok"):
            print(f"OK {s['key']:14} {s.get('period')} {s.get('value')} avg5={s.get('avg5')}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
