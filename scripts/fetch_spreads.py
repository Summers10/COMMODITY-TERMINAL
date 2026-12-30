#!/usr/bin/env python3
"""Daily delayed futures snapshot and calendar spreads.

ADM lists every contract month. SETTLE is used when every priced contract
on that market has a settle; otherwise LAST. History comes only from saved
daily snapshots. Nothing is backfilled. A failed rate fetch keeps the last
saved rate and its date. A failed price fetch keeps the previous spreads file.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from http_get import get_bytes  # noqa: E402
from spreads_lib import (  # noqa: E402
    MARKETS,
    choose_price_field,
    consecutive_pairs,
    contract_price,
    crosses_old_to_new,
    main_crosses_crop_year,
    days_in_month,
    delivery_window,
    dump_json,
    full_carry,
    load_json,
    main_pairs,
    months_apart,
    parse_adm_html,
    through_next_crop_year,
    visible_contracts,
    within_horizon,
    carry_measure,
    carry_per_month,
    crop_year,
    pct_of_carry,
    prior_session,
    spread_id,
    round_or_none,
    spread_value,
    snapshot_is_session,
)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "spreads.json"
SNAP_DIR = ROOT / "data" / "spreads"
ASSUMPTIONS = ROOT / "config" / "spreads_assumptions.json"
ADM = "https://www.e-adm.com/futr/futr_display.aspx?sym={sym}"
BOC = "https://www.bankofcanada.ca/valet/observations/V80691311/json?recent=1"
SOFR = "https://markets.newyorkfed.org/api/rates/secured/sofr/last/1.json"


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch_json(url):
    return json.loads(get_bytes(url, timeout=45, accept="application/json").decode("utf-8"))


def keep_rate(previous, fallback, key):
    saved = ((previous or {}).get("interest") or {}).get(key)
    if saved and saved.get("rate") is not None:
        return saved
    return dict(fallback[key])


def fetch_boc(previous, fallback, checked):
    try:
        doc = fetch_json(BOC)
        obs = (doc.get("observations") or [None])[0]
        rate = float(obs["V80691311"]["v"])
        as_of = obs["d"]
        label = ((doc.get("seriesDetail") or {}).get("V80691311") or {}).get("label")
        if label and label != "Prime rate":
            raise ValueError(f"unexpected Bank of Canada series label {label!r}")
        return {
            "rate": rate,
            "unit": "percent",
            "as_of": as_of,
            "checked": checked,
            "source": "Bank of Canada prime rate, series V80691311",
            "url": BOC,
            "kept": False,
        }
    except Exception as exc:  # noqa: BLE001
        print(f"Bank of Canada prime kept from last save ({exc})", file=sys.stderr)
        kept = keep_rate(previous, fallback, "boc_prime")
        kept = dict(kept)
        kept["kept"] = True
        return kept


def fetch_sofr(previous, fallback, checked):
    try:
        doc = fetch_json(SOFR)
        row = (doc.get("refRates") or [None])[0]
        if row.get("type") != "SOFR":
            raise ValueError(f"unexpected NY Fed rate type {row.get('type')!r}")
        return {
            "rate": float(row["percentRate"]),
            "unit": "percent",
            "as_of": row["effectiveDate"],
            "checked": checked,
            "source": "Federal Reserve Bank of New York SOFR",
            "url": SOFR,
            "kept": False,
        }
    except Exception as exc:  # noqa: BLE001
        print(f"SOFR kept from last save ({exc})", file=sys.stderr)
        kept = keep_rate(previous, fallback, "sofr")
        kept = dict(kept)
        kept["kept"] = True
        return kept


def snapshot_history(market_id):
    history = {}
    if not SNAP_DIR.exists():
        return history
    for path in sorted(SNAP_DIR.glob("*.json")):
        doc = load_json(path, {})
        market = ((doc.get("markets") or {}).get(market_id) or {})
        field = market.get("price_field") or "LAST"
        day = doc.get("snapshot_date") or path.stem
        for contract in market.get("contracts") or []:
            price = contract_price(contract, field)
            if price is None:
                continue
            history.setdefault(contract["key"], {})[day] = price
    return history


def merge_history(saved, incoming):
    out = {key: dict(series) for key, series in (saved or {}).items()}
    for key, series in (incoming or {}).items():
        dest = out.setdefault(key, {})
        dest.update(series)
    return out


def price_on(history, key, day):
    series = (history or {}).get(key) or {}
    if day in series:
        return series[day]
    return None


def build_spreads(market, contracts, field, history, history_source, storage, interest, as_of):
    priced = []
    for contract in contracts:
        price = contract_price(contract, field)
        priced.append({**contract, "price": price})
    pairs = [("calendar", near, far) for near, far in consecutive_pairs(priced)]
    pairs += [("main", near, far) for near, far in main_pairs(priced, market["new_crop_month"])]
    dates = sorted({day for series in history.values() for day in series})
    session_dates = [day for day in dates if snapshot_is_session(market["id"], day)]
    latest_hist = session_dates[-1] if session_dates else None
    day_ago = prior_session(session_dates, latest_hist, 1) if latest_hist else None
    week_ago = prior_session(session_dates, latest_hist, 7) if latest_hist else None
    rows = []
    for kind, near, far in pairs:
        near_px = near.get("price")
        far_px = far.get("price")
        value = spread_value(near_px, far_px)
        start, end, days = delivery_window(
            market["id"],
            near,
            far,
            snapshot_date=as_of,
            carry=market.get("carry", True),
        )
        months = months_apart(near, far)
        carry = full_carry(near_px, storage, interest, days) if market.get("carry", True) else None
        day_chg = None
        week_chg = None
        change_source = None
        latest = spread_value(price_on(history, near["key"], latest_hist), price_on(history, far["key"], latest_hist)) if latest_hist else None
        if day_ago and latest is not None:
            prev = spread_value(price_on(history, near["key"], day_ago), price_on(history, far["key"], day_ago))
            if prev is not None:
                day_chg = latest - prev
                change_source = history_source
        if week_ago and latest is not None:
            prev = spread_value(price_on(history, near["key"], week_ago), price_on(history, far["key"], week_ago))
            if prev is not None:
                week_chg = latest - prev
                change_source = history_source
        rows.append({
            "id": spread_id(near, far),
            "kind": kind,
            "near": near["label"],
            "far": far["label"],
            "near_key": near["key"],
            "far_key": far["key"],
            "value": round_or_none(value),
            "day_change": round_or_none(day_chg),
            "week_change": round_or_none(week_chg),
            "day_change_from": day_ago if day_chg is not None else None,
            "day_change_to": latest_hist if day_chg is not None else None,
            "week_change_from": week_ago if week_chg is not None else None,
            "week_change_to": latest_hist if week_chg is not None else None,
            "change_source": change_source,
            "days": days,
            "start_date": start.isoformat() if start else None,
            "end_date": end.isoformat() if end else None,
            "months": months,
            "carry_per_month": round_or_none(carry_per_month(value, months)),
            "full_carry": round_or_none(carry),
            "pct_carry": round_or_none(pct_of_carry(near_px, far_px, carry), 2) if market.get("carry", True) else None,
            "carry_pct": round_or_none(carry_measure(near_px, far_px, carry), 2) if market.get("carry", True) else None,
            "old_to_new": (
                False
                if not market.get("carry", True)
                else (
                    main_crosses_crop_year(near, far, priced[0], market["new_crop_month"])
                    if kind == "main"
                    else crosses_old_to_new(near, far, market["new_crop_month"])
                )
            ),
        })
    series = {}
    for row in rows:
        points = []
        for day in dates:
            value = spread_value(price_on(history, row["near_key"], day), price_on(history, row["far_key"], day))
            if value is None:
                continue
            points.append({"date": day, "value": value})
        if points:
            series[row["id"]] = [{"date": p["date"], "value": round_or_none(p["value"])} for p in points]
    return priced, rows, series


def shift_calendar(day, years=0, months=0, days=0):
    year = day.year - years
    month = day.month - months
    while month <= 0:
        month += 12
        year -= 1
    return date(year, month, min(day.day, days_in_month(year, month))) - timedelta(days=days)


def curve_on(history, contracts, day):
    prices = {}
    for contract in contracts:
        price = price_on(history, contract["key"], day)
        if price is not None:
            prices[contract["key"]] = round_or_none(price)
    return prices


def build_curves(contracts, history, snapshot_date, history_source):
    today = snapshot_date
    dates = sorted({stamp for series in history.values() for stamp in series})
    as_of = date.fromisoformat(today) if today else None
    curves = {
        "today": {
            "label": "Today",
            "date": today,
            "prices": {c["key"]: round_or_none(c.get("price")) for c in contracts if c.get("price") is not None},
        },
        "week": None,
        "month": None,
        "year": None,
        "missing": [],
        "source": history_source,
    }
    if not as_of:
        curves["missing"] = ["1 week ago", "1 month ago", "1 year ago"]
        return curves
    targets = [
        ("week", "1 week ago", shift_calendar(as_of, days=7)),
        ("month", "1 month ago", shift_calendar(as_of, months=1)),
        ("year", "1 year ago", shift_calendar(as_of, years=1)),
    ]
    for key, label, target in targets:
        found = prior_session(dates, target.isoformat(), 0)
        if not found or found == today:
            curves["missing"].append(label)
            continue
        prices = curve_on(history, contracts, found)
        if len(prices) < 2:
            curves["missing"].append(label)
            continue
        curves[key] = {"label": label, "date": found, "prices": prices}
    return curves


def write_snapshot(doc):
    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    day = None
    markets = {}
    for market_id, market in (doc.get("markets") or {}).items():
        day = market.get("snapshot_date") or day
        markets[market_id] = {
            "snapshot_date": market.get("snapshot_date"),
            "snapshot_time": market.get("snapshot_time"),
            "snapshot_zone": market.get("snapshot_zone"),
            "grabbed_at": market.get("grabbed_at"),
            "price_field": market.get("price_field"),
            "contracts": [
                {
                    "label": c["label"],
                    "key": c["key"],
                    "month": c["month"],
                    "year": c["year"],
                    "last": c.get("last"),
                    "settle": c.get("settle"),
                }
                for c in market.get("contracts") or []
            ],
        }
    if not day:
        return None
    path = SNAP_DIR / f"{day}.json"
    dump_json(path, {"snapshot_date": day, "saved_at": doc.get("updated"), "markets": markets})
    return path


def main():
    previous = load_json(OUT, {}) or {}
    assumptions = load_json(ASSUMPTIONS, {}) or {}
    storage_cfg = assumptions.get("storage") or {}
    fallback = assumptions.get("interest_fallback") or {}
    checked = datetime.now(timezone.utc).date().isoformat()
    interest = {
        "boc_prime": fetch_boc(previous, fallback, checked),
        "sofr": fetch_sofr(previous, fallback, checked),
    }

    markets = {}
    failures = []
    history_notes = []
    for spec in MARKETS:
        url = ADM.format(sym=spec["adm"])
        try:
            parsed = parse_adm_html(get_bytes(url, timeout=45), spec["price_style"])
        except Exception as exc:  # noqa: BLE001
            print(f"{spec['id']} ADM fetch failed ({exc})", file=sys.stderr)
            kept = (previous.get("markets") or {}).get(spec["id"])
            if kept:
                markets[spec["id"]] = kept
                failures.append(spec["id"])
                continue
            failures.append(spec["id"])
            continue
        parsed["contracts"] = visible_contracts(parsed["contracts"], spec.get("skip_months"))
        if spec.get("through_next_crop_year"):
            parsed["contracts"] = through_next_crop_year(parsed["contracts"], spec["new_crop_month"])
        if spec.get("horizon_months"):
            parsed["contracts"] = within_horizon(parsed["contracts"], parsed["snapshot_date"], spec["horizon_months"])
        field = choose_price_field(parsed["contracts"])
        grabbed_at = utc_now()
        carry = spec.get("carry", True)
        store = (storage_cfg.get(spec["id"]) or {}) if carry else {}
        rate = interest[spec["interest"]] if carry else {}
        snap_hist = snapshot_history(spec["id"])
        history = merge_history({}, snap_hist)
        if parsed["snapshot_date"]:
            today = {}
            for contract in parsed["contracts"]:
                price = contract_price(contract, field)
                if price is not None:
                    today[contract["key"]] = {parsed["snapshot_date"]: price}
            history = merge_history(history, today)
        history_source = "saved daily ADM snapshots" if history else None
        snap_days = sorted({day for series in snap_hist.values() for day in series})
        if len(snap_days) < 2:
            history_notes.append(f"{spec['label']}: snapshot history starts with this run; earlier sessions are not available")
        priced, spreads, series = build_spreads(
            spec,
            parsed["contracts"],
            field,
            history,
            history_source,
            store.get("rate"),
            rate.get("rate"),
            parsed["snapshot_date"],
        )
        markets[spec["id"]] = {
            "id": spec["id"],
            "label": spec["label"],
            "unit": spec["unit"],
            "decimals": spec.get("decimals", 2),
            "carry": carry,
            "adm": spec["adm"],
            "adm_url": url,
            "snapshot_date": parsed["snapshot_date"],
            "snapshot_time": parsed.get("snapshot_time"),
            "snapshot_zone": parsed.get("snapshot_zone"),
            "grabbed_at": grabbed_at,
            "price_field": field,
            "storage": store,
            "interest_key": spec["interest"] if carry else None,
            "contracts": [
                {
                    "label": c["label"],
                    "key": c["key"],
                    "month": c["month"],
                    "year": c["year"],
                    "last": c.get("last"),
                    "settle": c.get("settle"),
                    "price": c.get("price"),
                    "crop_year": crop_year(c, spec["new_crop_month"]),
                }
                for c in priced
            ],
            "new_crop_month": spec["new_crop_month"],
            "spreads": spreads,
            "history_source": history_source,
            "curves": build_curves(priced, history, parsed["snapshot_date"], history_source),
            "spread_history": {
                key: [{"date": p["date"], "value": round_or_none(p["value"])} for p in pts]
                for key, pts in series.items()
            },
        }
        print(f"{spec['label']}: {field} {parsed['snapshot_date']} {len(priced)} contracts")

    if not markets:
        if previous:
            print("All ADM fetches failed. Previous spreads file kept.", file=sys.stderr)
            return 1
        print("All ADM fetches failed and no previous spreads file exists.", file=sys.stderr)
        return 1

    doc = {
        "updated": utc_now(),
        "source": "ADM delayed futures snapshot",
        "interest": interest,
        "storage": storage_cfg,
        "history_notes": history_notes,
        "markets": markets,
    }
    dump_json(OUT, doc, indent=None)
    snap = write_snapshot(doc)
    print(f"Wrote {OUT}" + (f" and {snap}" if snap else ""))
    return 1 if failures and not previous else (1 if failures else 0)


if __name__ == "__main__":
    sys.exit(main())
