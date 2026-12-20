"""Seasonal scores stay. The Peak name does not."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VISIBLE = [
    "index.html",
    "README.md",
    "scripts/build_signals.py",
    "data/signals.json",
    "js/summary.js",
    "js/usda.js",
    "js/energy.js",
    "js/cattle.js",
    "scripts/fetch_hogs.py",
    "data/hogs.json",
]


def test_peak_is_not_named_as_a_source():
    for rel in VISIBLE:
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "Peak" not in text, rel
        assert "peak" not in text, rel
