"""Each data section can say when its figures are as of, without a second line of notes."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_as_of_stamps_use_the_info_control():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "function asofSpan" in page
    assert "function balanceAsOf" in page
    assert "function exportAsOf" in page
    assert "function weatherAsOf" in page
    assert "function cotAsOf" in page
    assert "function seasonalsAsOf" in page
    assert 'class="asof"' in page
    assert "prov-card" in page
    assert "<ul>" in page
    # The balance section header carries the sheet date. The hover repeats it.
    assert "secHdr('Supply and demand', when" in page
    assert "As of '+asof" in page or "As of " in page
    usda = (ROOT / "js" / "usda.js").read_text(encoding="utf-8")
    desk = (ROOT / "js" / "desk.js").read_text(encoding="utf-8")
    assert "function cgcWeeklyLines" in usda
    assert "deskDay(CGC.latest_date)" in desk
    assert "canola producer deliveries" in desk
    assert "canola domestic disappearance" in desk
    assert "canola visible stocks" in desk
