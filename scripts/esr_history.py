"""National weekly FAS export sales.

AgTransport republishes wheat, corn, and soybeans at
https://agtransport.usda.gov/Exports/Export-Sales/wnn7-29tu
with no API key. Country rows sum to the national total.

Soybean meal, soybean oil, and cotton are not in that file. Their
published weekly history, and a revised week of the grains, comes from
the FAS ESR weekly historical report:
https://esrqs.fas.usda.gov/api/reports/WeeklyHistorialReportData
That report is the current official revision of each week. It needs no key.
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, timedelta

try:
    from scripts.pace import esr_week
except ImportError:
    from pace import esr_week

SOURCE = "https://agtransport.usda.gov/resource/wnn7-29tu.json"
PAGE = "https://agtransport.usda.gov/Exports/Export-Sales/wnn7-29tu"

# First June that still leaves five complete wheat, corn, and soybean years
# before the 2026/27 season, plus the current season.
START = "2020-06-01T00:00:00.000"

CLASS_NAME = {
    "HRW": "WHEAT - HARD RED WINTER",
    "HRS": "WHEAT - HARD RED SPRING",
    "SRW": "WHEAT - SOFT RED WINTER",
    "White": "WHEAT - WHITE",
    "Durum": "WHEAT - DURUM",
}
SEASON = {
    "Corn": ("Sep", "Aug"),
    "Soybeans": ("Sep", "Aug"),
    "Wheat": ("Jun", "May"),
}
SINGLE = {
    "Corn": "CORN - UNMILLED",
    "Soybeans": "SOYBEANS",
}


def marketing_label(commodity, myear):
    start, end = SEASON[commodity]
    a, b = str(myear).split("/")
    return f"{start} {a}/{end} {b}"


def _num(value):
    if value is None or value == "":
        return None
    return float(value)


def _record(row, label, week):
    acc = _num(row.get("acc"))
    outs = _num(row.get("outs"))
    tot = _num(row.get("tot"))
    if tot is None and acc is not None and outs is not None:
        tot = acc + outs
    return {
        "net_sales": _num(row.get("net")),
        "weekly_exports": _num(row.get("wk")),
        "outstanding_sales": outs,
        "accumulated_exports": acc,
        "total_commitment": tot,
        "mkt_year": label,
        "mkt_year_week": week,
    }


def _add(bucket, row):
    for key in ("acc", "outs", "tot", "wk", "net"):
        n = _num(row.get(key))
        if n is None:
            continue
        bucket[key] = (bucket.get(key) or 0) + n


def rows_to_weeks(rows):
    """Country-summed rows to the history shape, one national total per week."""
    grouped = defaultdict(list)
    for row in rows:
        commodity = row.get("commodity")
        if commodity not in SEASON or not row.get("date") or not row.get("myear"):
            continue
        iso = str(row["date"])[:10]
        grouped[(iso, commodity, row["myear"])].append(row)

    by_date = defaultdict(list)
    for (iso, commodity, myear), parts in grouped.items():
        by_date[(iso, commodity)].append((myear, parts))

    weeks = {}
    for (iso, commodity), years in by_date.items():
        multi = len(years) > 1
        wheat_parts = []
        for myear, parts in years:
            label = marketing_label(commodity, myear)
            week = esr_week(iso, label)
            key = f"{iso}#{myear}" if multi else iso
            slot = weeks.setdefault(key, {})
            if commodity in SINGLE and len(parts) == 1 and not parts[0].get("type"):
                slot[SINGLE[commodity]] = _record(parts[0], label, week)
            if commodity == "Wheat":
                wheat_parts.append((myear, parts, label, week, key))
        if commodity == "Wheat":
            for myear, parts, label, week, key in wheat_parts:
                classes = {}
                total = {}
                for part in parts:
                    name = CLASS_NAME.get(part.get("type"))
                    if name:
                        classes[name] = _record(part, label, week)
                    _add(total, part)
                slot = weeks.setdefault(key, {})
                slot.update(classes)
                if total:
                    slot["ALL WHEAT"] = _record(total, label, week)
    return weeks


def download_rows(start=START):
    query = urllib.parse.urlencode({
        "$select": "date,myear,commodity,type,sum(accexportscmy) as acc,sum(outsalescmy) as outs,sum(totcommcmy) as tot,sum(wkexportscmy) as wk,sum(netsalescmy) as net",
        "$where": f"date >= '{start}' AND (commodity='Corn' OR commodity='Soybeans' OR commodity='Wheat')",
        "$group": "date,myear,commodity,type",
        "$order": "date",
        "$limit": "50000",
    }, safe="$',=()")
    req = urllib.request.Request(SOURCE + "?" + query, headers={"User-Agent": "commodity-terminal"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        payload = json.load(resp)
    if not isinstance(payload, list) or not payload:
        raise ValueError("AgTransport export-sales query returned no rows")
    return payload


# A week saved from the live file before WeeklyExports was read, or before the
# marketing-year split was stored. These are the fields a later official row
# is allowed to fill. A complete week is left alone.
CORE_FIELDS = ("net_sales", "weekly_exports")
ESR_HISTORY = "https://esrqs.fas.usda.gov/api/reports/WeeklyHistorialReportData"
ESR_COMMODITIES = "https://esrqs.fas.usda.gov/api/lookups/Commodities"


def _blank(rec):
    return any(rec.get(field) is None for field in CORE_FIELDS)


def _whole(value):
    if value is None or value == "":
        return None
    number = float(value)
    return int(number) if number.is_integer() else number


def shift_marketing_year(label, delta=-1):
    """'Sep 2026/Aug 2027' -> 'Sep 2025/Aug 2026'. The month names stay put."""
    if not label:
        return None
    return re.sub(r"\d{4}", lambda match: str(int(match.group(0)) + delta), str(label))


def _esr_context():
    try:
        from scripts.fetch_exports import export_ssl_context
    except ImportError:
        from fetch_exports import export_ssl_context
    return export_ssl_context()


def _get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "commodity-terminal", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=120, context=_esr_context()) as resp:
        payload = json.load(resp)
    if not isinstance(payload, list):
        raise ValueError("FAS ESR query did not return a list")
    return payload


def commodity_ids():
    """Published ESR commodity id for each commodity name."""
    ids = {}
    for row in _get_json(ESR_COMMODITIES):
        name = str(row.get("commodityName") or "").strip()
        if name and row.get("id") is not None:
            ids[name] = row["id"]
    return ids


def download_historical(commodity_id):
    """Every published week for one commodity. The current official revision."""
    query = urllib.parse.urlencode({
        "WeekEndingDate": "12/31/2026",
        "CommodityId": commodity_id,
    })
    return _get_json(ESR_HISTORY + "?" + query)


def _index_historical(rows):
    """(date, marketing year) and (marketing year, week number) -> published row."""
    by_date = {}
    by_week = {}
    for row in rows:
        day = str(row.get("weekEndingDate") or "")[:10]
        label = row.get("myDefinition")
        if not day or not label:
            continue
        by_date[(day, label)] = row
        week = row.get("weekNumber")
        if week is not None:
            by_week[(label, int(week))] = row
    return by_date, by_week


def _prior_history(weeks, name, label, week_number):
    """The same marketing-year week last year, already stored from a published report."""
    prior_label = shift_marketing_year(label)
    if not prior_label or week_number is None:
        return None
    found = None
    for key, comms in weeks.items():
        other = comms.get(name)
        if not isinstance(other, dict) or other.get("mkt_year") != prior_label:
            continue
        stored = other.get("mkt_year_week")
        number = int(stored) if stored is not None else esr_week(key[:10], prior_label)
        if number != int(week_number):
            continue
        if found is None or (len(key) == 10 and len(found[0]) > 10):
            found = (key, other)
    return found[1] if found else None


def _apply_official(weeks, key, name, rec, src, by_week):
    """Fill null core fields from the published row. A partial week also takes
    the current official revision of the other balance fields, then YoY is
    recomputed from the published prior-year week. Nothing is interpolated.
    Returns the list of fields that changed."""
    changed = []
    was_partial = _blank(rec)
    mapping = {
        "weekly_exports": src.get("weeklyExport"),
        "net_sales": src.get("netSales"),
        "outstanding_sales": src.get("outstandingSales"),
        "accumulated_exports": src.get("accumulatedExport"),
    }
    revised = False
    for field, raw in mapping.items():
        value = _whole(raw)
        if value is None:
            continue
        current = rec.get(field)
        if current is None:
            rec[field] = value
            changed.append(field)
        elif was_partial and abs(float(current) - float(value)) > 0.5:
            rec[field] = value
            changed.append(field)
            revised = True
    week = src.get("weekNumber")
    if rec.get("mkt_year_week") is None and week is not None:
        rec["mkt_year_week"] = int(week)
        changed.append("mkt_year_week")
    if rec.get("accumulated_exports") is not None and rec.get("outstanding_sales") is not None:
        total = rec["accumulated_exports"] + rec["outstanding_sales"]
        if rec.get("total_commitment") is None or (revised and abs(float(rec.get("total_commitment") or 0) - float(total)) > 0.5):
            rec["total_commitment"] = total
            changed.append("total_commitment")
    if revised or rec.get("yoy_accum_exports_pct") is None or rec.get("yoy_total_commitment_pct") is None:
        prev_acc = prev_tot = None
        stored = _prior_history(weeks, name, rec.get("mkt_year"), week)
        if stored is not None:
            prev_acc = stored.get("accumulated_exports")
            prev_tot = stored.get("total_commitment")
        elif week is not None and rec.get("mkt_year"):
            prior = by_week.get((shift_marketing_year(rec["mkt_year"]), int(week)))
            if prior is not None:
                prev_acc = _whole(prior.get("accumulatedExport"))
                prev_out = _whole(prior.get("outstandingSales"))
                prev_tot = None if prev_acc is None or prev_out is None else prev_acc + prev_out
        if rec.get("accumulated_exports") is not None and prev_acc not in (None, 0):
            rec["yoy_accum_exports_pct"] = (float(rec["accumulated_exports"]) - float(prev_acc)) / abs(float(prev_acc)) * 100
            changed.append("yoy_accum_exports_pct")
        elif revised:
            rec["yoy_accum_exports_pct"] = None
        if rec.get("total_commitment") is not None and prev_tot not in (None, 0):
            rec["yoy_total_commitment_pct"] = (float(rec["total_commitment"]) - float(prev_tot)) / abs(float(prev_tot)) * 100
            changed.append("yoy_total_commitment_pct")
        elif revised:
            rec["yoy_total_commitment_pct"] = None
    return changed


def repair_partial_weeks(weeks, rows_by_name=None):
    """Fill any stored week whose net sales or weekly exports were never published into the file.

    rows_by_name, when passed, maps a commodity name to ESR historical rows
    so a test can run without the network. Otherwise each commodity that still
    has a hole is downloaded once.
    """
    names = sorted({name for comms in weeks.values() for name, rec in comms.items() if isinstance(rec, dict) and _blank(rec)})
    if not names:
        return []
    if rows_by_name is None:
        ids = commodity_ids()
        rows_by_name = {}
        for name in names:
            if name not in ids:
                continue
            rows_by_name[name] = download_historical(ids[name])
    notes = []
    for name in names:
        rows = rows_by_name.get(name)
        if not rows:
            continue
        by_date, by_week = _index_historical(rows)
        for key, comms in weeks.items():
            rec = comms.get(name)
            if not isinstance(rec, dict) or not _blank(rec):
                continue
            src = by_date.get((key[:10], rec.get("mkt_year")))
            if not src:
                notes.append(f"{key} {name}: still unpublished")
                continue
            changed = _apply_official(weeks, key, name, rec, src, by_week)
            if changed:
                notes.append(f"{key} {name}: {', '.join(changed)}")
    return notes


def merge_public_history(weeks, rows):
    """Add a missing week, or fill null net sales and weekly exports on a week already saved.

    A week that already has both core fields is left as it is. AgTransport does
    not carry meal, oil, or cotton; those stay for the ESR historical repair.
    """
    built = rows_to_weeks(rows)
    added = 0
    for iso, comms in built.items():
        dest = weeks.setdefault(iso, {})
        for name, rec in comms.items():
            if name in dest:
                current = dest[name]
                if not _blank(current):
                    continue
                for field in ("net_sales", "weekly_exports", "outstanding_sales", "accumulated_exports", "total_commitment", "mkt_year", "mkt_year_week"):
                    if current.get(field) is None and rec.get(field) is not None:
                        current[field] = rec[field]
                        added += 1
                continue
            if rec.get("accumulated_exports") is None or rec.get("outstanding_sales") is None:
                continue
            dest[name] = rec
            added += 1
    return added


# The AgTransport backfill is wheat, corn, and soybeans from June 2020.
# These commodities are on the same FAS report but were never copied into
# that window, so the year-ago column has nothing to match.
BACKFILL_NAMES = (
    "ALL UPLAND COTTON",
    "COTTON - AMERICAN PIMA - RAW, EXTRA LONG STAPLE",
    "COTTON - UPLAND RAW, 1 1/16 INCHES AND OVER",
    "COTTON - UPLAND RAW, 1 INCH UP TO 1 1/16 INCHES",
    "COTTON - UPLAND - RAW, UNDER 1 INCH",
    "SOYBEAN CAKE AND MEAL",
    "SOYBEAN OIL",
    "COTTONSEED",
    "COTTONSEED CAKE AND MEAL",
    "COTTONSEED OIL",
)


def year_token(label):
    years = re.findall(r"\d{4}", str(label or ""))
    if len(years) < 2:
        return None
    return years[0] + "/" + years[1]


def _history_start(weeks, name):
    dates = [key[:10] for key, comms in weeks.items() if isinstance(comms.get(name), dict)]
    return min(dates) if dates else None


def _record_from_historical(row):
    """One published national week. A missing FAS figure stays null."""
    acc = _whole(row.get("accumulatedExport"))
    outs = _whole(row.get("outstandingSales"))
    week = row.get("weekNumber")
    return {
        "net_sales": _whole(row.get("netSales")),
        "weekly_exports": _whole(row.get("weeklyExport")),
        "outstanding_sales": outs,
        "accumulated_exports": acc,
        "total_commitment": None if acc is None or outs is None else acc + outs,
        "yoy_accum_exports_pct": None,
        "yoy_total_commitment_pct": None,
        "mkt_year": row.get("myDefinition"),
        "mkt_year_week": int(week) if week is not None else None,
    }


def _yoy_from_prior(rec, by_week):
    week = rec.get("mkt_year_week")
    label = rec.get("mkt_year")
    if week is None or not label:
        return
    prior = by_week.get((shift_marketing_year(label), int(week)))
    if not prior:
        return
    prev_acc = _whole(prior.get("accumulatedExport"))
    prev_out = _whole(prior.get("outstandingSales"))
    prev_tot = None if prev_acc is None or prev_out is None else prev_acc + prev_out
    if rec.get("accumulated_exports") is not None and prev_acc not in (None, 0):
        rec["yoy_accum_exports_pct"] = (float(rec["accumulated_exports"]) - float(prev_acc)) / abs(float(prev_acc)) * 100
    if rec.get("total_commitment") is not None and prev_tot not in (None, 0):
        rec["yoy_total_commitment_pct"] = (float(rec["total_commitment"]) - float(prev_tot)) / abs(float(prev_tot)) * 100


def _stored(weeks, day, token, name, label):
    plain = weeks.get(day, {}).get(name)
    if isinstance(plain, dict) and plain.get("mkt_year") == label:
        return plain
    if not token:
        return None
    hashed = weeks.get(f"{day}#{token}", {}).get(name)
    if isinstance(hashed, dict) and hashed.get("mkt_year") == label:
        return hashed
    return None


def backfill_published_weeks(weeks, names=BACKFILL_NAMES, start=None, end=None, rows_by_name=None):
    """Copy published weeks that the grain backfill never stored.

    The window matches corn and soybeans: from June 2020 through the latest
    week already on file. A week that already has net sales and weekly exports
    is left alone. A figure the historical report does not contain stays null.
    """
    start = start or START[:10]
    if end is None:
        dated = [key[:10] for key in weeks if len(key) >= 10]
        end = max(dated) if dated else start
    opened = date.fromisoformat(start) + timedelta(days=14)
    pending = []
    for name in names:
        first = _history_start(weeks, name)
        if first is None or date.fromisoformat(first) > opened:
            pending.append(name)
    if not pending:
        return []
    if rows_by_name is None:
        ids = commodity_ids()
        rows_by_name = {}
        for name in pending:
            if name not in ids:
                continue
            rows_by_name[name] = download_historical(ids[name])
    notes = []
    for name in pending:
        rows = rows_by_name.get(name)
        if not rows:
            notes.append(f"{name}: not in the FAS weekly historical report")
            continue
        _by_date, by_week = _index_historical(rows)
        added = 0
        empty = []
        last = ""
        for row in rows:
            day = str(row.get("weekEndingDate") or "")[:10]
            label = row.get("myDefinition")
            if day:
                last = max(last, day)
            if not day or not label or day < start or day > end:
                continue
            if row.get("weeklyExport") is None or row.get("netSales") is None:
                empty.append(day)
            token = year_token(label)
            existing = _stored(weeks, day, token, name, label)
            rec = _record_from_historical(row)
            _yoy_from_prior(rec, by_week)
            if existing is not None:
                if not _blank(existing):
                    continue
                for field, value in rec.items():
                    if existing.get(field) is None and value is not None:
                        existing[field] = value
                added += 1
                continue
            plain = weeks.get(day, {}).get(name)
            if plain is None:
                weeks.setdefault(day, {})[name] = rec
            else:
                weeks.setdefault(f"{day}#{token}", {})[name] = rec
            added += 1
        notes.append(f"{name}: {added} published weeks, history ends {last or '—'}")
        if empty:
            notes.append(f"{name}: FAS left net sales or weekly exports empty on {', '.join(empty[:8])}")
        if last and last < end:
            notes.append(f"{name}: no published week after {last}")
    return notes
