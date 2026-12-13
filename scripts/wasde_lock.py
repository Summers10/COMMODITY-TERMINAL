"""Cell lock for one WASDE edition.

The locked cells apply only while the saved files still say they are that
edition (WASDE number, release month, and wheat-class report month). A later
monthly report is a new edition and is accepted. The fetch workflow then
rewrites this lock onto the new edition, so the next run of that same edition
is checked again. A change that keeps the edition's number and month is refused.
"""
from __future__ import annotations

import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK_PATH = os.path.join(ROOT, "tests", "wasde_edition_lock.json")
WHEAT_EXPORTERS = (
    "United States", "European Union", "Russia", "Canada",
    "Australia", "Ukraine", "Argentina",
)


def _edition(psd_meta, wheat):
    meta = psd_meta or {}
    doc = wheat or {}
    number = str(meta.get("wasde_number") or doc.get("wasde_number") or "")
    release = str(meta.get("wasde_release") or "")[:7]
    month = str(doc.get("report_month") or "")
    return number, release, month


def same_edition(psd_meta, wheat, lock):
    """True only when the files are still the edition the lock was written for."""
    number, release, month = _edition(psd_meta, wheat)
    return (
        number == str(lock.get("wasde_number") or "")
        and release == str(lock.get("wasde_release") or "")[:7]
        and month == str(lock.get("report_month") or "")
    )


def locked_cells_ok(psd, wheat, lock):
    """A new edition is accepted. A cell change inside the locked edition is not."""
    if not same_edition((psd or {}).get("_meta"), wheat, lock):
        return True
    try:
        hrw = wheat["series"]["Hard Red Winter"]
        total = 0
        for name in WHEAT_EXPORTERS:
            total += psd["Wheat"][name]["2026"]["pr"]
        prior = (hrw.get("prior") or {}).get("es")
        return (
            hrw["2026"]["pr"] == lock["hrw_2026_pr"]
            and hrw["2026"]["es"] == lock["hrw_2026_es"]
            and prior == lock["hrw_prior_es"]
            and total == lock["wheat_exporter_production_2026"]
        )
    except (KeyError, TypeError):
        return False


def build_lock(psd, wheat):
    total = 0
    for name in WHEAT_EXPORTERS:
        total += psd["Wheat"][name]["2026"]["pr"]
    hrw = wheat["series"]["Hard Red Winter"]
    meta = psd["_meta"]
    return {
        "wasde_number": str(meta["wasde_number"]),
        "wasde_release": meta["wasde_release"],
        "report_month": wheat.get("report_month"),
        "hrw_2026_pr": hrw["2026"]["pr"],
        "hrw_2026_es": hrw["2026"]["es"],
        "hrw_prior_es": (hrw.get("prior") or {}).get("es"),
        "wheat_exporter_production_2026": total,
    }


def write_lock(psd=None, wheat=None):
    if psd is None or wheat is None:
        with open(os.path.join(ROOT, "data", "psd_data.json")) as f:
            psd = json.load(f)
        with open(os.path.join(ROOT, "data", "wheat_class.json")) as f:
            wheat = json.load(f)
    lock = build_lock(psd, wheat)
    with open(LOCK_PATH, "w") as f:
        json.dump(lock, f, indent=2)
        f.write("\n")
    return lock


if __name__ == "__main__":
    written = write_lock()
    print(
        f"WASDE-{written['wasde_number']} {written['report_month']} "
        f"HRW ending stocks {written['hrw_2026_es']}"
    )
