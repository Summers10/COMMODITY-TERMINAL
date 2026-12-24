#!/usr/bin/env python3
"""Daily delayed futures snapshot and calendar spreads.

ADM lists every contract month. SETTLE is used when every priced contract
on that market has a settle; otherwise LAST. Yahoo daily closes backfill
corn, soybeans, Chicago wheat and KC wheat. Canola and Minneapolis history
comes only from saved snapshots. A failed rate fetch keeps the last saved
rate and its date. A failed price fetch keeps the previous spreads file.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from http_get import get_bytes  # noqa: E402
from spreads_lib import (  # noqa: E402
    MARKETS,
    choose_price_field,
    consecutive_pairs,
    contract_price,
    days_between_months,
    dump_json,
    full_carry,
    load_json,
    main_pairs,
    parse_adm_html,
    pct_of_carry,
    prior_session,
    spread_id,
    round_or_none,
    spread_value,
    yahoo_symbol,
)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "spreads.json"
SNAP_DIR = ROOT / "data" / "spreads"
ASSUMPTIONS = ROOT / "config" / "spreads_assumptions.json"
ADM = "https://www.e-adm.com/futr/futr_display.aspx?sym={sym}"
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1d&range=2y"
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


def fetch_yahoo_history(market, contracts):
    root = market.get("yahoo")
    if not root:
        return {}, None
    history = {}
    source = "Yahoo Finance daily close"
    for contract in contracts:
        symbol = yahoo_symbol(root, contract)
        try:
            doc = fetch_json(YAHOO.format(symbol=symbol))
        except Exception as exc:  # noqa: BLE001
            print(f"  Yahoo {symbol} failed ({exc})", file=sys.stderr)
            continue
        result = ((doc.get("chart") or {}).get("result") or [None])[0]
        if not result:
            print(f"  Yahoo {symbol} had no chart", file=sys.stderr)
            continue
        stamps = result.get("timestamp") or []
        closes = (((result.get("indicators") or {}).get("quote") or [{}])[0]).get("close") or []
        series = {}
        for stamp, close in zip(stamps, closes):
            if close is None:
                continue
            day = datetime.fromtimestamp(stamp, timezone.utc).date().isoformat()
            series[day] = float(close)
        if series:
            history[contract["key"]] = series
    return history, source if history else None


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
    latest_hist = dates[-1] if dates else None
    day_ago = prior_session(dates, latest_hist, 1) if latest_hist else None
    week_ago = prior_session(dates, latest_hist, 7) if latest_hist else None
    rows = []
    for kind, near, far in pairs:
        near_px = near.get("price")
        far_px = far.get("price")
        value = spread_value(near_px, far_px)
        days = days_between_months(near, far)
        carry = full_carry(near_px, storage, interest, days)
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
            "change_source": change_source,
            "days": days,
            "full_carry": round_or_none(carry),
            "pct_carry": round_or_none(pct_of_carry(near_px, far_px, carry), 2),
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


def write_snapshot(doc):
    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    day = None
    markets = {}
    for market_id, market in (doc.get("markets") or {}).items():
        day = market.get("snapshot_date") or day
        markets[market_id] = {
            "snapshot_date": market.get("snapshot_date"),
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
        field = choose_price_field(parsed["contracts"])
        store = storage_cfg.get(spec["id"]) or {}
        rate = interest[spec["interest"]]
        saved_hist = ((previous.get("markets") or {}).get(spec["id"]) or {}).get("history") or {}
        yahoo_hist, yahoo_source = fetch_yahoo_history(spec, parsed["contracts"])
        snap_hist = snapshot_history(spec["id"])
        history = merge_history(saved_hist, yahoo_hist)
        history = merge_history(history, snap_hist)
        if parsed["snapshot_date"]:
            today = {}
            for contract in parsed["contracts"]:
                price = contract_price(contract, field)
                if price is not None:
                    today[contract["key"]] = {parsed["snapshot_date"]: price}
            history = merge_history(history, today)
        sources = []
        if yahoo_source:
            sources.append(yahoo_source)
        if snap_hist:
            sources.append("saved daily ADM snapshots")
        history_source = "; ".join(sources) if sources else None
        if spec["id"] in ("canola", "minneapolis_wheat") and not snap_hist and not saved_hist:
            history_notes.append(f"{spec['label']}: no saved contract history in the repo or git history")
        elif yahoo_source:
            history_notes.append(f"{spec['label']}: backfilled from {yahoo_source}")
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
            "adm_url": url,
            "snapshot_date": parsed["snapshot_date"],
            "price_field": field,
            "storage": store,
            "interest_key": spec["interest"],
            "contracts": [
                {
                    "label": c["label"],
                    "key": c["key"],
                    "month": c["month"],
                    "year": c["year"],
                    "last": c.get("last"),
                    "settle": c.get("settle"),
                    "price": c.get("price"),
                }
                for c in priced
            ],
            "spreads": spreads,
            "history_source": history_source,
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
