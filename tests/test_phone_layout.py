"""The site has one desktop layout. Phone-specific assets and branches are gone."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_phone_layout_files_and_branches_are_removed():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    spreads = (ROOT / "js" / "spreads.js").read_text(encoding="utf-8")
    assert not (ROOT / "phone.css").exists()
    assert not (ROOT / "phone.js").exists()
    assert "phone.css" not in page
    assert "phone.js" not in page
    assert "printPhone" not in page
    assert "calTipFromTap" not in page
    assert "showCalTipFromTap" not in page
    assert "SPREADS_PHONE" not in spreads
    assert "spreadsPhoneLayout" not in spreads
    assert "data-compact" not in spreads
    pages = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    assert "phone.css" not in pages
    assert "phone.js" not in pages
