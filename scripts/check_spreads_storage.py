#!/usr/bin/env python3
"""Monthly check of published storage rates.

ICE canola comes from the delivery-fee PDF. Corn and soybeans come from the
current CBOT rulebooks. Wheat comes from recent CME VSR special-executive
reports. A rate is rewritten only when a parsed published figure changed.
A failed fetch leaves the last saved rate and date in place and exits 0.
"""
from __future__ import annotations

import io
import os
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pdfplumber

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from http_get import get_bytes  # noqa: E402
from spreads_lib import dump_json, load_json  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ASSUMPTIONS = ROOT / "config" / "spreads_assumptions.json"
ICE_PDF = "https://www.ice.com/publicdocs/Canola_DelShip.pdf"
CORN_PDF = "https://www.cmegroup.com/content/dam/cmegroup/rulebook/CBOT/I/10.pdf"
SOY_PDF = "https://www.cmegroup.com/content/dam/cmegroup/rulebook/CBOT/II/11/11.pdf"


def pdf_text(url, attempts=4):
    blob = get_bytes(url, timeout=60, attempts=attempts)
    if not blob.startswith(b"%PDF"):
        raise ValueError(f"{url} was not a PDF")
    with pdfplumber.open(io.BytesIO(blob)) as doc:
        return "\n".join((page.extract_text() or "") for page in doc.pages)


def parse_canola(text):
    compact = re.sub(r"\s+", "", text)
    match = re.search(
        r"TransactionFacilitationFee.*?\$([0-9]+(?:\.[0-9]+)?)pertonneperday",
        compact,
        flags=re.I,
    )
    if not match:
        raise ValueError("ICE canola TFF not found")
    return float(match.group(1))


def parse_cap(text, commodity):
    match = re.search(
        rf"premium charges on {commodity} shall not exceed\s+([0-9]+(?:\.[0-9]+)?)/100",
        text,
        flags=re.I,
    )
    if not match:
        raise ValueError(f"{commodity} premium cap not found")
    return float(match.group(1)) / 100.0


def ser_url(year, month, number):
    return f"https://www.cmegroup.com/content/dam/cmegroup/notices/ser/{year}/{month:02d}/ser-{number}.pdf"


def parse_vsr(text):
    found = {}
    compact = re.sub(r"\s+", " ", text)
    wheat = re.search(
        r"Wheat and Mini-Sized Wheat Futures.*?(?:will not change from the current maximum charge of|to)\s+([0-9]+(?:\.[0-9]+)?)/100s of one cent per bushel per day",
        compact,
        flags=re.I,
    )
    kc = re.search(
        r"KC HRW.*?Futures.*?(?:will not change from the current maximum charge of|to)\s+([0-9]+(?:\.[0-9]+)?)/100s of one cent per bushel per day",
        compact,
        flags=re.I,
    )
    hrs = re.search(
        r"Hard Red Spring Wheat Futures.*?(?:will not change from the current maximum charge of|to)\s+([0-9]+(?:\.[0-9]+)?)/100s of one cent per bushel per day",
        compact,
        flags=re.I,
    )
    scheduled = re.search(
        r"increase from 16\.5/100s of one cent per bushel per day.*?to 26\.5/100s of one cent per bushel per day on ([A-Za-z]+ \d{1,2}, \d{4})",
        compact,
        flags=re.I,
    )
    if wheat:
        found["chicago_wheat"] = float(wheat.group(1)) / 100.0
    if kc:
        found["kc_wheat"] = float(kc.group(1)) / 100.0
    if hrs:
        found["minneapolis_wheat"] = float(hrs.group(1)) / 100.0
    if scheduled:
        when = datetime.strptime(scheduled.group(1), "%B %d, %Y").date()
        if date.today() >= when:
            found["chicago_wheat"] = 0.265
            found["kc_wheat"] = 0.265
    date_match = re.search(r"DATE:\s+([A-Za-z]+ \d{1,2}, \d{4})", compact)
    ser_match = re.search(r"SER#:\s*(\d+)", compact)
    return found, (date_match.group(1) if date_match else None), (int(ser_match.group(1)) if ser_match else None)


def latest_vsr(last_ser):
    today = date.today()
    months = []
    year, month = today.year, today.month
    for _ in range(4):
        months.append((year, month))
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    start = max(1, int(last_ser or 9800))
    best = None
    misses = 0
    for number in range(start, start + 40):
        found = False
        for year, month in months:
            url = ser_url(year, month, number)
            try:
                text = pdf_text(url, attempts=1)
            except Exception:
                continue
            found = True
            if "Variable Storage Rate" not in text and "Hard Red Spring" not in text:
                break
            rates, source_date, ser = parse_vsr(text)
            if rates:
                stamp = (ser or number, source_date or "")
                if best is None or stamp > best[0]:
                    best = (stamp, rates, source_date, ser or number, url, text)
            break
        if found:
            misses = 0
        else:
            misses += 1
            if misses >= 12:
                break
    return best


def maybe_update(entry, rate, source, source_date, url, checked):
    changed = entry.get("rate") != rate
    entry["checked"] = checked
    if changed:
        entry["rate"] = rate
        entry["source"] = source
        entry["source_date"] = source_date
        entry["url"] = url
    return changed


def main():
    doc = load_json(ASSUMPTIONS, None)
    if not doc:
        print("No assumptions file to check.", file=sys.stderr)
        return 0
    checked = datetime.now(timezone.utc).date().isoformat()
    storage = doc.setdefault("storage", {})
    changed = []

    try:
        rate = parse_canola(pdf_text(ICE_PDF))
        if maybe_update(
            storage["canola"],
            rate,
            "ICE canola Transaction Facilitation Fee, ICE delivery fee schedule",
            checked,
            ICE_PDF,
            checked,
        ):
            changed.append("canola")
        else:
            storage["canola"]["checked"] = checked
    except Exception as exc:  # noqa: BLE001
        print(f"ICE canola fee kept ({exc})", file=sys.stderr)

    try:
        rate = parse_cap(pdf_text(CORN_PDF), "corn")
        if maybe_update(
            storage["corn"],
            rate,
            "CBOT corn futures rule 10108, maximum premium charge",
            checked,
            CORN_PDF,
            checked,
        ):
            changed.append("corn")
    except Exception as exc:  # noqa: BLE001
        print(f"CBOT corn storage kept ({exc})", file=sys.stderr)

    try:
        rate = parse_cap(pdf_text(SOY_PDF), "soybeans")
        if maybe_update(
            storage["soybeans"],
            rate,
            "CBOT soybean futures rule 11108, maximum premium charge",
            checked,
            SOY_PDF,
            checked,
        ):
            changed.append("soybeans")
    except Exception as exc:  # noqa: BLE001
        print(f"CBOT soybean storage kept ({exc})", file=sys.stderr)

    try:
        best = latest_vsr(doc.get("last_ser"))
        if not best:
            raise ValueError("no VSR notice parsed")
        _stamp, rates, source_date, ser, url, _text = best
        iso = datetime.strptime(source_date, "%B %d, %Y").date().isoformat() if source_date else checked
        labels = {
            "chicago_wheat": "Chicago SRW wheat",
            "kc_wheat": "KC HRW wheat",
            "minneapolis_wheat": "Hard Red Spring Wheat",
        }
        for key, rate in rates.items():
            if key not in storage:
                continue
            if maybe_update(
                storage[key],
                rate,
                f"CME SER {ser}, {labels[key]} storage",
                iso,
                url,
                checked,
            ):
                changed.append(key)
            else:
                storage[key]["checked"] = checked
        if ser:
            doc["last_ser"] = max(int(doc.get("last_ser") or 0), ser)
    except Exception as exc:  # noqa: BLE001
        print(f"CME wheat storage kept ({exc})", file=sys.stderr)

    dump_json(ASSUMPTIONS, doc)
    if changed:
        print("Updated storage:", ", ".join(changed))
    else:
        print("Storage rates unchanged. Checked dates refreshed where a source was read.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
