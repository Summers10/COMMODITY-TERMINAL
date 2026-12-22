"""Canola lines from the AAFC outlook the fetch recorded.

The sheet must match data/aafc/<date>.json for the date in sd.json.
A release that has been read from the published table is listed here,
so a saved file that disagrees with that table fails the audit.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "data" / "aafc"

PUBLISHED_KEYS = (
    "ha_harv", "t_ha", "prod", "imp", "supply", "exp", "fi", "fwd", "dom", "end", "price",
)

# Figures read from the published Canada Outlook tables.
# 19 November 2026 is the outlook main still holds. 18 December 2026 is the
# table at canada-outlook-principal-field-crops-2026-12-18-0.
PUBLISHED = {
    "2026-11-19": {
        "2025-2026": {"end": 1889},
        "2026-2027": {
            "ha_harv": 9406, "t_ha": 2.34, "prod": 22051, "imp": 130,
            "supply": 24069, "exp": 7700, "fi": 14000, "fwd": 450,
            "dom": 14501, "end": 1868, "price": 805,
        },
    },
    "2026-12-18": {
        "2024-2025": {"end": 1597},
        "2025-2026": {
            "ha_harv": 8705, "t_ha": 2.55, "prod": 22227, "imp": 109,
            "supply": 23934, "exp": 8956, "fi": 12891, "fwd": 130,
            "dom": 13089, "end": 1889, "price": 711,
        },
        "2026-2027": {
            "ha_harv": 9312, "t_ha": 2.18, "prod": 20290, "imp": 130,
            "supply": 22308, "exp": 6300, "fi": 14000, "fwd": 250,
            "dom": 14301, "end": 1707, "price": 805,
        },
    },
}


def load_archive(day):
    path = ARCHIVE / f"{day}.json"
    assert path.is_file(), f"no saved AAFC outlook for {day}"
    data = json.loads(path.read_text())
    assert isinstance(data, dict) and data, day
    return data


def assert_archive_matches_published(day, archive=None):
    archive = archive if archive is not None else load_archive(day)
    published = PUBLISHED.get(day)
    if not published:
        return archive
    for year, lines in published.items():
        row = archive.get(year)
        assert row, f"{day} outlook has no {year} column"
        for key, value in lines.items():
            assert row.get(key) == value, f"{day} {year} {key}: saved {row.get(key)} != published {value}"
    return archive


def assert_sheet_matches_outlook(sheet, outlook_row, label):
    for key in PUBLISHED_KEYS:
        if key not in outlook_row:
            continue
        assert sheet.get(key) == outlook_row[key], (
            f"{label} {key}: sheet {sheet.get(key)} != outlook {outlook_row[key]}"
        )
    for key in ("prod", "exp", "dom", "end", "supply"):
        assert sheet.get(key) is not None and sheet[key] > 0, f"{label} {key} is missing"
    supply = sheet["beg"] + sheet["prod"] + sheet["imp"]
    use = sheet["exp"] + sheet["dom"] + sheet["end"]
    assert abs(supply - sheet["supply"]) <= 3, label
    assert abs(use - sheet["supply"]) <= 3, label
