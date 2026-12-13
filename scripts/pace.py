"""Pace maths for CGC canola and USDA export sales.

The browser copy is js/pace.js. tests/test_pace.py checks both against a
hand-computed fixture.
"""
from __future__ import annotations

import calendar
from datetime import date, datetime


EARLY_WEEKS = 8
CGC_WEEKS = 52
ESR_WEEKS = 52
MONTHS = {
    "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
    "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12,
}


def _num(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    if n != n:  # NaN
        return None
    return n


def fas_int(v):
    """Restore a tonne count that JSON stored as 33464468.999999996."""
    n = _num(v)
    if n is None:
        return None
    r = round(n)
    if abs(n - r) < 1e-3:
        return float(r)
    return n


def pace_metrics(ytd, forecast, week, year_weeks, weekly, shares):
    """One pace row.

    weekly is the last four weekly rates, oldest first. Exactly four
    finite values are required. shares is the share of each of five prior
    complete years' final total reached by this week. Fewer than five, or
    a missing share, leaves the five-year average empty.

    Weeks 1 to 8 still report the five-year share. The projection and the
    forecast gap are left empty (projection_reason 'early').
    """
    ytd_n = _num(ytd)
    forecast_n = _num(forecast)
    week_n = _num(week)
    weeks_n = _num(year_weeks)
    early = week_n is not None and 1 <= week_n <= EARLY_WEEKS
    pct = (ytd_n / forecast_n * 100.0) if (ytd_n is not None and forecast_n not in (None, 0.0)) else None
    avg4 = None
    if weekly is not None and len(weekly) == 4:
        rates = [_num(v) for v in weekly]
        if all(v is not None for v in rates):
            avg4 = sum(rates) / 4.0
    weeks_left = (weeks_n - week_n) if (weeks_n is not None and week_n is not None) else None
    needed = None
    if forecast_n is not None and ytd_n is not None and weeks_left is not None and weeks_left > 0:
        needed = (forecast_n - ytd_n) / weeks_left
    share_avg = None
    if shares is not None and len(shares) == 5:
        vals = [_num(v) for v in shares]
        if all(v is not None and v >= 0 for v in vals):
            share_avg = sum(vals) / 5.0
    projection = None
    if early:
        projection_reason = "early"
    elif ytd_n is not None and share_avg:
        projection = ytd_n / share_avg
        projection_reason = None
    else:
        projection_reason = "missing"
    vs = (projection - forecast_n) if (projection is not None and forecast_n is not None) else None
    vs_pct = (vs / forecast_n * 100.0) if (vs is not None and forecast_n not in (None, 0.0)) else None
    return {
        "ytd": ytd_n,
        "forecast": forecast_n,
        "pct": pct,
        "share_avg": share_avg,
        "share_pct": None if share_avg is None else share_avg * 100.0,
        "needed": needed,
        "avg4": avg4,
        "projection": projection,
        "projection_reason": projection_reason,
        "vs": vs,
        "vs_pct": vs_pct,
        "weeks_left": weeks_left,
        "early": early,
    }


def pace_ending(parts):
    """Ending stocks on a pace basis. Every component is required."""
    keys = ("bs", "pr", "im", "dc", "ex")
    vals = {k: _num(parts.get(k)) for k in keys}
    if any(v is None for v in vals.values()):
        return None
    supply = vals["bs"] + vals["pr"] + vals["im"]
    use = vals["dc"] + vals["ex"]
    if not use:
        return {"supply": supply, "use": use, "end": None, "stu": None}
    end = supply - use
    return {"supply": supply, "use": use, "end": end, "stu": end / use * 100.0}


def canola_domestic(dom, fi, crush):
    """Published domestic use, with food and industrial replaced by the crush pace."""
    dom_n, fi_n, crush_n = _num(dom), _num(fi), _num(crush)
    if None in (dom_n, fi_n, crush_n):
        return None
    return dom_n - fi_n + crush_n


def pace_domestic(published, component, pace):
    """Swap one component inside domestic use. A missing pace keeps the published total."""
    published_n = _num(published)
    if published_n is None:
        return None
    component_n, pace_n = _num(component), _num(pace)
    if component_n is None or pace_n is None:
        return published_n
    return published_n - component_n + pace_n


def model_production(area_1000_ac, yield_per_ac, per_unit):
    """Production in the sheet's unit from published area and a yield per acre.

    Thousand acres times bushels per acre, divided by bushels per tonne, is
    thousand tonnes. Thousand acres times pounds per acre, divided by 480,
    is thousand 480-pound bales.
    """
    area, yld, factor = _num(area_1000_ac), _num(yield_per_ac), _num(per_unit)
    if area is None or yld is None or not factor:
        return None
    return area * yld / factor


def pace_yield_production(model, commodity, country, year, area_1000_ac, per_unit, yield_key="yield_bu_ac"):
    """Model yield, and production as published area times that yield.

    A crop-report row stores Canada production as the national harvested
    area times that yield. Pace uses that stored figure. Any other stored
    production is ignored. No yield leaves production unpublished.
    """
    found = yield_lookup(model, commodity, country, year)
    if not found:
        return None
    yld = _num(found.get(yield_key))
    if yld is None:
        return None
    basis = found.get("yield_basis") or ""
    stored = _num(found.get("crop_report_production_1000mt")) if basis == "crop reports" else None
    production = stored if stored is not None else model_production(area_1000_ac, yld, per_unit)
    return {
        "yield_per_ac": yld,
        "production": production,
        "basis": basis,
        "note": found.get("source") or "",
    }


def pace_stocks(end, stu):
    """A negative pace ending stock is not shown. Stocks to use is blank with it."""
    end_n = _num(end)
    if end_n is None:
        return None
    if end_n < 0:
        return {"end": None, "stu": None, "shortfall": True, "note": "Pace use exceeds supply"}
    return {"end": end_n, "stu": _num(stu), "shortfall": False}


def pace_balance(bs, pr, im, dc, ex, supply=None):
    """Ending stocks are supply minus total use. Production may be the model."""
    parts = {"bs": _num(bs), "pr": _num(pr), "im": _num(im), "dc": _num(dc), "ex": _num(ex)}
    if any(v is None for v in parts.values()):
        return None
    summed = parts["bs"] + parts["pr"] + parts["im"]
    supply_n = _num(supply)
    supply_v = summed if supply_n is None else supply_n
    use = parts["dc"] + parts["ex"]
    if not use:
        return {"supply": supply_v, "use": use, "end": None, "stu": None}
    end = supply_v - use
    return {"supply": supply_v, "use": use, "end": end, "stu": end / use * 100.0}


def first_thursday(year, month):
    first = date(int(year), int(month), 1)
    offset = (calendar.THURSDAY - first.weekday()) % 7
    return first.fromordinal(first.toordinal() + offset)


def esr_week(period, mkt_year):
    """Marketing-year week. Week 1 ends on the first Thursday of the start month."""
    if not period or not mkt_year:
        return None
    text = str(period)[:10]
    try:
        if "/" in text:
            end = datetime.strptime(text, "%m/%d/%Y").date()
        else:
            end = date.fromisoformat(text)
    except ValueError:
        return None
    head = str(mkt_year).split("/")[0].split()
    if len(head) < 2 or head[0] not in MONTHS or not head[1].isdigit():
        return None
    start = first_thursday(int(head[1]), MONTHS[head[0]])
    delta = (end - start).days
    if delta < 0 or delta % 7 != 0:
        return None
    return delta // 7 + 1


def _iso(period):
    text = str(period or "")[:10]
    if not text:
        return None
    try:
        if "/" in text:
            return datetime.strptime(text, "%m/%d/%Y").date().isoformat()
        return date.fromisoformat(text).isoformat()
    except ValueError:
        return None


def trailing_weekly(records):
    """Last four weekly rates when the reports are seven days apart."""
    if not records or len(records) < 4:
        return None
    ordered = sorted(records, key=lambda r: r.get("iso") or "")
    last = ordered[-4:]
    values = []
    for i, row in enumerate(last):
        n = _num(row.get("value"))
        if n is None or not row.get("iso"):
            return None
        if i:
            prev = date.fromisoformat(last[i - 1]["iso"])
            cur = date.fromisoformat(row["iso"])
            if (cur - prev).days != 7:
                return None
        values.append(n)
    return values


def _record(node):
    if not isinstance(node, dict):
        return None
    if isinstance(node.get("total"), dict):
        flat = dict(node["total"])
        if node.get("mkt_year") and not flat.get("mkt_year"):
            flat["mkt_year"] = node["mkt_year"]
        return flat
    return node


def cgc_at(arr, week):
    if not arr or week is None or week < 1 or week > len(arr):
        return None
    return _num(arr[week - 1])


def cgc_shares(cgc, key, week):
    """Shares for the five most recent complete crop years. A hole blanks the set."""
    grains = ((cgc or {}).get("grains") or {}).get("canola") or {}
    current = (cgc or {}).get("current")
    prior = [y for y in (cgc or {}).get("years") or [] if y != current]
    shares = []
    for cy in prior:
        arr = (grains.get(cy) or {}).get(key) or []
        last = None
        last_w = 0
        for i, v in enumerate(arr):
            n = _num(v)
            if n is not None:
                last = n
                last_w = i + 1
        if last_w < 50 or last in (None, 0.0):
            continue
        v = cgc_at(arr, week)
        shares.append(None if v is None else v / last)
        if len(shares) == 5:
            break
    if len(shares) < 5 or any(v is None for v in shares):
        return None
    return shares


def cgc_weekly(arr, week):
    if week is None or week < 4:
        return None
    out = []
    for w in range(week - 3, week + 1):
        v = cgc_at(arr, w)
        if v is None:
            return None
        out.append(v)
    return out


def cgc_pace_row(cgc, cy_key, wk_key, forecast):
    if not cgc or not ((cgc.get("grains") or {}).get("canola")):
        return None
    week = cgc.get("latest_week")
    cur = (cgc.get("grains") or {}).get("canola", {}).get(cgc.get("current")) or {}
    ytd = cgc_at(cur.get(cy_key), week)
    weekly = cgc_weekly(cur.get(wk_key), week)
    shares = cgc_shares(cgc, cy_key, week)
    metrics = pace_metrics(ytd, forecast, week, CGC_WEEKS, weekly, shares)
    metrics["week"] = week
    return metrics


def fas_shares(weeks, field, week, current_my):
    """Share of each of the five prior complete marketing years."""
    by_year = {}
    for iso, node in (weeks or {}).items():
        rec = _record(node)
        if not rec:
            continue
        my = rec.get("mkt_year")
        if not my or my == current_my:
            continue
        w = rec.get("mkt_year_week")
        w = int(w) if _num(w) is not None else esr_week(iso, my)
        if not w:
            continue
        by_year.setdefault(my, {})[int(w)] = fas_int(rec.get(field))
    complete = []
    for my, pts in by_year.items():
        if not pts:
            continue
        last_w = max(pts)
        final = pts.get(last_w)
        if last_w < ESR_WEEKS or final in (None, 0.0):
            continue
        start = esr_week_year(my)
        complete.append((start or 0, my, pts, final))
    complete.sort(key=lambda row: row[0], reverse=True)
    picked = complete[:5]
    if len(picked) < 5:
        return None
    shares = []
    for _, _, pts, final in picked:
        v = pts.get(int(week))
        if v is None:
            return None
        shares.append(v / final)
    return shares


def esr_week_year(mkt_year):
    head = str(mkt_year or "").split("/")[0].split()
    if len(head) >= 2 and head[1].isdigit():
        return int(head[1])
    return None


def _series_points(weeks, current, value_key, weekly_key):
    rows = {}
    my = (current or {}).get("mkt_year")
    for iso, node in (weeks or {}).items():
        rec = _record(node)
        if not rec or rec.get("mkt_year") != my:
            continue
        rows[_iso(iso) or iso] = rec
    if current:
        iso = _iso(current.get("period_ending"))
        if iso:
            rows[iso] = current
    points = []
    ordered = sorted((iso, rec) for iso, rec in rows.items() if iso)
    prev_cum = None
    for iso, rec in ordered:
        weekly = fas_int(rec.get(weekly_key))
        cum = fas_int(rec.get(value_key))
        if weekly is None and cum is not None and prev_cum is not None:
            weekly = cum - prev_cum
        if cum is not None:
            prev_cum = cum
        points.append({"iso": iso, "value": weekly, "cum": cum})
    return points


def build_series_pace(weeks, current, forecast, year_weeks=ESR_WEEKS):
    """Shipments and commitments versus one export forecast, in the current unit."""
    current = current or {}
    my = current.get("mkt_year")
    week = current.get("mkt_year_week")
    week = int(week) if _num(week) is not None else esr_week(current.get("period_ending"), my)
    ship_pts = _series_points(weeks, current, "accumulated_exports", "weekly_exports")
    comm_pts = _series_points(weeks, current, "total_commitment", "net_sales")
    # Published weekly exports and net sales are the rate. The cumulative
    # difference above is only a fill when a week did not print a rate.
    # A four-week average still requires four printed or filled rates on a
    # seven-day grid, which trailing_weekly enforces.
    shipments = pace_metrics(
        fas_int(current.get("accumulated_exports")),
        forecast,
        week,
        year_weeks,
        trailing_weekly(ship_pts),
        fas_shares(weeks, "accumulated_exports", week, my) if week else None,
    )
    commitments = pace_metrics(
        fas_int(current.get("total_commitment")),
        forecast,
        week,
        year_weeks,
        trailing_weekly(comm_pts),
        fas_shares(weeks, "total_commitment", week, my) if week else None,
    )
    shipments["week"] = week
    commitments["week"] = week
    return {"shipments": shipments, "commitments": commitments, "week": week}


def _year_ok(row_year, year):
    if row_year is None or row_year == "":
        return True
    text = str(row_year)
    want = str(year)
    return text == want or text[:4] == want or want[:4] == text[:4]


def _yield_from_mapping(node, year):
    if not isinstance(node, dict):
        return None
    if any(k in node for k in ("yield_bu_ac", "yield_lb_ac", "production_1000mt")):
        if _year_ok(node.get("year"), year):
            return node
        return None
    for key, child in node.items():
        if _year_ok(key, year) and isinstance(child, dict):
            return child
    return None


def yield_lookup(model, commodity, country, year):
    """Read a yield-model file. Unknown shapes and unknown units are ignored."""
    found = None
    if isinstance(model, dict) and isinstance(model.get("rows"), list):
        for row in model["rows"]:
            if not isinstance(row, dict):
                continue
            if row.get("commodity") == commodity and row.get("country") == country and _year_ok(row.get("year"), year):
                found = row
    elif isinstance(model, dict):
        root = model.get("commodities") if isinstance(model.get("commodities"), dict) else model
        country_node = (root.get(commodity) or {}).get(country) if isinstance(root, dict) else None
        found = _yield_from_mapping(country_node, year)
    if not isinstance(found, dict):
        return None
    out = {}
    for key in ("yield_bu_ac", "yield_lb_ac", "production_1000mt", "crop_report_production_1000mt"):
        n = _num(found.get(key))
        if n is not None:
            out[key] = n
    unit = str(found.get("unit") or "")
    model_yield = _num(found.get("model_yield"))
    if model_yield is not None and "yield_bu_ac" not in out and unit in ("", "bu/acre", "bu/ac"):
        out["yield_bu_ac"] = model_yield
    crop_report = _num(found.get("crop_report_yield_bu_ac"))
    if crop_report is not None:
        out["yield_bu_ac"] = crop_report
        out["yield_basis"] = "crop reports"
    if not out:
        return None
    if out.get("yield_basis") == "crop reports":
        out["source"] = found.get("crop_report_note") or found.get("source") or ""
    else:
        out["source"] = found.get("source") or ""
        if "yield_bu_ac" in out:
            out["yield_basis"] = found.get("yield_basis") or "trend"
    out["as_of"] = found.get("as_of") or found.get("asOf") or ""
    return out


def processing_lookup(model, commodity, country, year):
    """Domestic-use pace only when the file says the figure replaces that row.

    A crush or ethanol tonne count on its own is not domestic use.
    """
    rows = []
    if isinstance(model, dict) and isinstance(model.get("rows"), list):
        rows = [r for r in model["rows"] if isinstance(r, dict)]
    elif isinstance(model, dict):
        root = model.get("commodities") if isinstance(model.get("commodities"), dict) else model
        node = (root.get(commodity) or {}).get(country) if isinstance(root, dict) else None
        if isinstance(node, dict):
            if any(k in node for k in ("domestic_1000mt", "domestic_use_1000mt", "value_1000mt", "crush_1000mt", "ethanol_1000mt")):
                rows = [dict(node, commodity=commodity, country=country)]
            else:
                for key, child in node.items():
                    if isinstance(child, dict) and _year_ok(key, year):
                        rows.append(dict(child, year=key, commodity=commodity, country=country))
    chosen = None
    for row in rows:
        if row.get("commodity") not in (None, commodity) or row.get("country") not in (None, country):
            continue
        if not _year_ok(row.get("year"), year):
            continue
        measure = str(row.get("measure") or row.get("kind") or "").lower()
        applies = str(row.get("applies_to") or row.get("row") or "").lower()
        value = _num(row.get("domestic_use_1000mt"))
        if value is None:
            value = _num(row.get("domestic_1000mt"))
        explicit = applies in ("dc", "domestic", "domestic use", "domestic_use") or measure in ("domestic", "domestic use", "domestic_use")
        if value is None and explicit:
            value = _num(row.get("value_1000mt"))
        if value is None or not explicit:
            continue
        chosen = {
            "value_1000mt": value,
            "replaces_domestic": True,
            "source": row.get("source") or "",
            "as_of": row.get("as_of") or row.get("asOf") or "",
        }
    return chosen


# Million bushels to thousand tonnes. Same factors as the balance sheet.
_BU_PER_MT = {"Soybeans": 36.7437, "Corn": 39.368}
_NASS_ROWS = {
    "Soybeans": ("soy", "Soybeans crushed"),
    "Corn": ("corn_alcohol", "Corn for fuel alcohol"),
}


def domestic_for_ending(published, proc):
    """Only a figure the file marks as domestic use enters the stocks identity."""
    if isinstance(proc, dict) and proc.get("replaces_domestic") and _num(proc.get("value_1000mt")) is not None:
        return _num(proc["value_1000mt"])
    return _num(published)


def nass_use_pace(model, commodity):
    """Seasonal crush or fuel-alcohol pace from data/processing.json.

    The figure is shown on the domestic-use row. It is not domestic use, so it
    does not enter ending stocks.
    """
    spec = _NASS_ROWS.get(commodity)
    if not isinstance(model, dict) or spec is None:
        return None
    block = model.get(spec[0])
    if not isinstance(block, dict):
        return None
    row = next((r for r in block.get("rows") or [] if isinstance(r, dict) and r.get("label") == spec[1]), None)
    pace = row.get("pace") if isinstance(row, dict) else None
    implied = _num(pace.get("implied")) if isinstance(pace, dict) else None
    if implied is None or row.get("unit") != "million bu":
        return None
    seasons = pace.get("share_years")
    per = _BU_PER_MT[commodity]
    forecast = _num(pace.get("forecast"))
    note = spec[1] + ". This replaces only that component inside domestic use, not all of domestic use."
    if isinstance(seasons, list) and len(seasons) != 5:
        note += f" The average uses {len(seasons)} seasons."
    return {
        "value_1000mt": implied * 1000.0 / per,
        "forecast_1000mt": None if forecast is None else forecast * 1000.0 / per,
        "million_bu": implied,
        "replaces_domestic": False,
        "label": spec[1],
        "source": block.get("source") or "",
        "as_of": block.get("release") or "",
        "note": note,
    }
