"""Shared parsers and full-carry maths for the Spreads page.

Prices stay in published units after conversion to the page units:
canola CAD per tonne; corn, soybeans and wheat cents per bushel.
Softs, energy and livestock stay in the units ADM prints.
Nothing is estimated or interpolated.
"""
from __future__ import annotations

import html
import json
import re
from datetime import date, datetime, timedelta
from calendar import monthrange

try:
    from spreads_calendar import first_delivery_day, MARKET_CALENDAR, snapshot_is_session
except ImportError:
    from scripts.spreads_calendar import first_delivery_day, MARKET_CALENDAR, snapshot_is_session

MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}
MONTH_LABEL = {
    1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun",
    7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec",
}
YAHOO_MONTH = {
    1: "F", 2: "G", 3: "H", 4: "J", 5: "K", 6: "M",
    7: "N", 8: "Q", 9: "U", 10: "V", 11: "X", 12: "Z",
}

MARKETS = [
    {
        "id": "canola",
        "label": "ICE canola",
        "adm": "RS-WC",
        "unit": "CAD/t",
        "price_style": "decimal",
        "yahoo": None,
        "interest": "boc_prime",
        "new_crop_month": 11,
        "skip_months": [9],
    },
    {
        "id": "corn",
        "label": "CBOT corn",
        "adm": "ZC",
        "unit": "¢/bu",
        "price_style": "eighths",
        "yahoo": "ZC",
        "interest": "sofr",
        "new_crop_month": 12,
    },
    {
        "id": "soybeans",
        "label": "CBOT soybeans",
        "adm": "ZS",
        "unit": "¢/bu",
        "price_style": "eighths",
        "yahoo": "ZS",
        "interest": "sofr",
        "new_crop_month": 11,
    },
    {
        "id": "chicago_wheat",
        "label": "Chicago SRW wheat",
        "adm": "ZW",
        "unit": "¢/bu",
        "price_style": "eighths",
        "yahoo": "ZW",
        "interest": "sofr",
        "new_crop_month": 7,
    },
    {
        "id": "kc_wheat",
        "label": "KC HRW wheat",
        "adm": "KE",
        "unit": "¢/bu",
        "price_style": "eighths",
        "yahoo": "KE",
        "interest": "sofr",
        "new_crop_month": 7,
    },
    {
        "id": "minneapolis_wheat",
        "label": "Minneapolis spring wheat",
        "adm": "MWE-MIAX",
        "unit": "¢/bu",
        "price_style": "dollars",
        "yahoo": None,
        "interest": "sofr",
        "new_crop_month": 7,
        "skip_months": [],
    },
    {
        "id": "soybean_meal",
        "label": "CBOT soybean meal",
        "adm": "ZM",
        "unit": "$/ton",
        "price_style": "decimal",
        "yahoo": None,
        "interest": "sofr",
        "new_crop_month": 10,
    },
    {
        "id": "soybean_oil",
        "label": "CBOT soybean oil",
        "adm": "ZL",
        "unit": "¢/lb",
        "price_style": "decimal",
        "yahoo": None,
        "interest": "sofr",
        "new_crop_month": 10,
    },
    {
        "id": "oats",
        "label": "CBOT oats",
        "adm": "ZO",
        "unit": "¢/bu",
        "price_style": "eighths",
        "yahoo": None,
        "interest": "sofr",
        "new_crop_month": 7,
        "through_next_crop_year": True,
        "carry": True,
        "decimals": 2,
    },
    {
        "id": "sugar",
        "label": "ICE Sugar #11",
        "adm": "SB",
        "unit": "¢/lb",
        "price_style": "decimal",
        "yahoo": None,
        "interest": None,
        "new_crop_month": 10,
        "carry": False,
        "decimals": 2,
    },
    {
        "id": "cotton",
        "label": "ICE cotton",
        "adm": "CT",
        "unit": "¢/lb",
        "price_style": "decimal",
        "yahoo": None,
        "interest": None,
        "new_crop_month": 12,
        "carry": False,
        "decimals": 2,
    },
    {
        "id": "coffee",
        "label": "ICE coffee",
        "adm": "KC",
        "unit": "¢/lb",
        "price_style": "decimal",
        "yahoo": None,
        "interest": None,
        "new_crop_month": 12,
        "carry": False,
        "decimals": 2,
    },
    {
        "id": "cocoa",
        "label": "ICE cocoa",
        "adm": "CC",
        "unit": "$/t",
        "price_style": "decimal",
        "yahoo": None,
        "interest": None,
        "new_crop_month": 12,
        "carry": False,
        "decimals": 0,
    },
    {
        "id": "wti",
        "label": "NYMEX WTI crude",
        "adm": "CL",
        "unit": "$/bbl",
        "price_style": "decimal",
        "yahoo": None,
        "interest": None,
        "new_crop_month": 1,
        "carry": False,
        "decimals": 2,
    },
    {
        "id": "natural_gas",
        "label": "NYMEX natural gas",
        "adm": "NG",
        "unit": "$/MMBtu",
        "price_style": "decimal",
        "yahoo": None,
        "interest": None,
        "new_crop_month": 1,
        "carry": False,
        "decimals": 3,
        "horizon_months": 24,
    },
    {
        "id": "rbob",
        "label": "NYMEX RBOB gasoline",
        "adm": "XRB=1",
        "unit": "$/gal",
        "price_style": "decimal",
        "yahoo": None,
        "interest": None,
        "new_crop_month": 1,
        "carry": False,
        "decimals": 4,
    },
    {
        "id": "ulsd",
        "label": "NYMEX ULSD",
        "adm": "HO",
        "unit": "$/gal",
        "price_style": "decimal",
        "yahoo": None,
        "interest": None,
        "new_crop_month": 1,
        "carry": False,
        "decimals": 4,
    },
    {
        "id": "live_cattle",
        "label": "CME live cattle",
        "adm": "LE",
        "unit": "¢/lb",
        "price_style": "decimal",
        "yahoo": None,
        "interest": None,
        "new_crop_month": 1,
        "carry": False,
        "decimals": 3,
    },
    {
        "id": "lean_hogs",
        "label": "CME lean hogs",
        "adm": "HE",
        "unit": "¢/lb",
        "price_style": "decimal",
        "yahoo": None,
        "interest": None,
        "new_crop_month": 1,
        "carry": False,
        "decimals": 3,
    },
    {
        "id": "feeder_cattle",
        "label": "CME feeder cattle",
        "adm": "GF",
        "unit": "¢/lb",
        "price_style": "decimal",
        "yahoo": None,
        "interest": None,
        "new_crop_month": 1,
        "carry": False,
        "decimals": 3,
    },
]
for _market in MARKETS:
    _market.setdefault("carry", True)
    _market.setdefault("decimals", 2)
MARKET_BY_ID = {m["id"]: m for m in MARKETS}


def parse_month_label(text):
    match = re.match(r"([A-Za-z]{3})\s+(\d{2})$", (text or "").strip())
    if not match:
        return None
    month = MONTHS.get(match.group(1).lower())
    if not month:
        return None
    year = 2000 + int(match.group(2))
    return {
        "label": f"{MONTH_LABEL[month]} {match.group(2)}",
        "month": month,
        "year": year,
        "key": f"{year:04d}-{month:02d}",
    }


def parse_price(raw, style):
    if raw is None:
        return None
    text = html.unescape(str(raw)).strip().replace(",", "")
    if text in ("", "-", "–", "—"):
        return None
    sign = 1
    if text[0] in "+-":
        if text[0] == "-":
            sign = -1
        text = text[1:]
    if style == "eighths" or "'" in text:
        if "'" not in text:
            return None
        whole, eighths = text.split("'", 1)
        if not re.fullmatch(r"\d+", whole or "0") or not re.fullmatch(r"\d+", eighths or ""):
            return None
        value = int(whole or 0) + int(eighths) / 8.0
        return sign * value
    try:
        value = float(text)
    except ValueError:
        return None
    if style == "dollars":
        value *= 100.0
    return sign * value


def parse_adm_html(blob, style):
    text = blob.decode("utf-8", "replace") if isinstance(blob, (bytes, bytearray)) else blob
    date_match = re.search(
        r"Delayed Futures Snapshot on\s*([0-9]{1,2}/[0-9]{1,2}/[0-9]{4})(?:\s+([0-9]{1,2}:[0-9]{2}(?::[0-9]{2})?\s*(?:[AP]M)?)\s*([A-Za-z]{2,4}))?",
        text,
    )
    snapshot = None
    snapshot_time = None
    snapshot_zone = None
    if date_match:
        snapshot = datetime.strptime(date_match.group(1), "%m/%d/%Y").date().isoformat()
        if date_match.group(2) and date_match.group(3):
            snapshot_time = date_match.group(2).strip()
            snapshot_zone = date_match.group(3).strip().upper()
    table = re.search(r'id="ctl00_cphCustomerContent_gvFutrList".*?</table>', text, flags=re.I | re.S)
    if not table:
        raise ValueError("ADM futures table not found")
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", table.group(0), flags=re.I | re.S)
    contracts = []
    for row in rows[1:]:
        cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, flags=re.I | re.S)
        clean = []
        for cell in cells:
            plain = re.sub(r"<[^>]+>", " ", cell)
            plain = html.unescape(re.sub(r"\s+", " ", plain)).strip()
            clean.append(plain)
        if len(clean) < 8:
            continue
        month = parse_month_label(clean[0])
        if not month:
            continue
        last = parse_price(clean[1], style)
        settle = parse_price(clean[7], style)
        contracts.append({
            **month,
            "last": last,
            "settle": settle,
            "change": parse_price(clean[2], style),
        })
    if not contracts:
        raise ValueError("ADM futures table had no contract rows")
    return {
        "snapshot_date": snapshot,
        "snapshot_time": snapshot_time,
        "snapshot_zone": snapshot_zone,
        "contracts": contracts,
    }


def choose_price_field(contracts):
    priced = [c for c in contracts if c.get("last") is not None or c.get("settle") is not None]
    if priced and all(c.get("settle") is not None for c in priced):
        return "SETTLE"
    return "LAST"


def contract_price(contract, field):
    if field == "SETTLE" and contract.get("settle") is not None:
        return contract["settle"]
    return contract.get("last")


def _as_date(value):
    if value is None or value == "":
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    return date.fromisoformat(str(value)[:10])


def delivery_window(market_id, near, far, snapshot_date=None, carry=None):
    """Days from the nearby first delivery day to the deferred first delivery day.

    For grain and oilseed carry, once the snapshot date is on or after the
    nearby first delivery day, the start moves to that snapshot date. The
    snapshot date is used. The wall clock is not used. If the snapshot
    is on or after the deferred first delivery day, days are not available.
    Non-grain markets keep the first-delivery-day to first-delivery-day count.
    """
    if market_id not in MARKET_CALENDAR:
        return None, None, None
    if carry is None:
        carry = bool((MARKET_BY_ID.get(market_id) or {}).get("carry", True))
    start = first_delivery_day(market_id, near["year"], near["month"])
    end = first_delivery_day(market_id, far["year"], far["month"])
    snap = _as_date(snapshot_date)
    if carry and snap is not None and snap >= start:
        start = snap
        if snap >= end:
            return start, end, None
    days = (end - start).days
    if carry and days <= 0:
        return start, end, None
    return start, end, days


def full_carry(nearby_price, storage_per_day, interest_pct, days):
    if nearby_price is None or storage_per_day is None or interest_pct is None or days is None:
        return None
    storage = storage_per_day * days
    interest = nearby_price * (interest_pct / 100.0) * days / 365.0
    return storage + interest


def spread_value(near_price, far_price):
    if near_price is None or far_price is None:
        return None
    return near_price - far_price


def pct_of_carry(near_price, far_price, carry):
    if near_price is None or far_price is None or carry in (None, 0):
        return None
    return (near_price - far_price) / carry * 100.0


def carry_measure(near_price, far_price, carry):
    """(deferred − nearby) / full carry, in percent. Used for the 80/20 boxes."""
    if near_price is None or far_price is None or carry in (None, 0):
        return None
    return (far_price - near_price) / carry * 100.0


def carry_per_month(spread, months):
    if spread is None or months in (None, 0):
        return None
    return spread / months


def months_apart(near, far):
    return (far["year"] - near["year"]) * 12 + (far["month"] - near["month"])


def crop_year(contract, new_crop_month):
    if contract["month"] >= new_crop_month:
        return contract["year"]
    return contract["year"] - 1


def is_old_crop(contract, new_crop_month):
    return contract["month"] < new_crop_month


def crosses_old_to_new(near, far, new_crop_month):
    """Calendar rule: old-crop nearby into new crop of the next crop year."""
    if not is_old_crop(near, new_crop_month):
        return False
    if is_old_crop(far, new_crop_month):
        return False
    return crop_year(far, new_crop_month) == crop_year(near, new_crop_month) + 1


def main_crosses_crop_year(near, far, front, new_crop_month):
    """Main-table rule: nearby is still in the front contract's crop year, deferred is later."""
    front_year = crop_year(front, new_crop_month)
    return crop_year(near, new_crop_month) == front_year and crop_year(far, new_crop_month) > front_year


def visible_contracts(contracts, skip_months):
    skip = set(skip_months or [])
    return [c for c in contracts if c["month"] not in skip]


def through_next_crop_year(contracts, new_crop_month):
    """Keep the front crop year and the following crop year. Drop later contracts."""
    if not contracts:
        return []
    front_year = crop_year(contracts[0], new_crop_month)
    return [c for c in contracts if crop_year(c, new_crop_month) <= front_year + 1]


def within_horizon(contracts, snapshot_date, months):
    """Keep contracts whose month is within `months` of the snapshot month."""
    if not contracts or not snapshot_date or not months:
        return contracts
    snap = date.fromisoformat(snapshot_date)
    snap_index = snap.year * 12 + snap.month
    return [c for c in contracts if (c["year"] * 12 + c["month"] - snap_index) <= months]


def consecutive_pairs(contracts):
    return [(contracts[i], contracts[i + 1]) for i in range(len(contracts) - 1)]


def main_pairs(contracts, new_crop_month):
    if len(contracts) < 2:
        return []
    nearby = contracts[0]
    consecutive = {(a["key"], b["key"]) for a, b in consecutive_pairs(contracts)}
    pairs = []
    seen = set()

    def add(near, far):
        key = (near["key"], far["key"])
        if key in consecutive or key in seen or near["key"] == far["key"]:
            return
        seen.add(key)
        pairs.append((near, far))

    for far in contracts[1:]:
        if months_apart(nearby, far) <= 14:
            add(nearby, far)
    by_month = {}
    for contract in contracts:
        by_month.setdefault(contract["month"], []).append(contract)
    for month, rows in by_month.items():
        rows = sorted(rows, key=lambda c: c["year"])
        for i in range(len(rows) - 1):
            add(rows[i], rows[i + 1])
    old = [c for c in contracts if c["month"] != new_crop_month]
    new = [c for c in contracts if c["month"] == new_crop_month]
    if old and new:
        add(old[0], new[0])
    return pairs


def spread_id(near, far):
    return f"{near['label']}/{far['label']}"


def yahoo_symbol(root, contract):
    return f"{root}{YAHOO_MONTH[contract['month']]}{str(contract['year'])[-2:]}.CBT"


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError):
        return default


def dump_json(path, doc, indent=2):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(doc, handle, indent=indent, sort_keys=False)
        handle.write("\n")


def round_or_none(value, digits=4):
    if value is None:
        return None
    return round(float(value), digits)


def prior_session(history_dates, as_of, lag_days):
    target = date.fromisoformat(as_of) - timedelta(days=lag_days)
    prior = [d for d in history_dates if d <= target.isoformat()]
    return prior[-1] if prior else None


def days_in_month(year, month):
    return monthrange(year, month)[1]
