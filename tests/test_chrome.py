"""Page chrome: one title, one header height, one section gap."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_site_title_is_uppercase_and_bold():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert page.count("WINNIPEG COMMODITY TRADING") >= 3
    assert "Winnipeg Commodity Trading" not in page
    assert "font-weight:900" in page


def test_page_headers_share_one_fixed_height():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert page.count('class="page-topbar"') == 3
    assert "USDA Balance" not in page
    assert "<h1>Fundamentals</h1>" in page
    assert "height:48px;min-height:48px;max-height:48px" in page
    assert "flex-wrap:nowrap" in page
    # The commodity controls are under the bar, so they cannot change its height.
    top = page.split('id="topbar"', 1)[1].split("</div>", 1)[0]
    assert "comm-toggle" not in top
    assert "id=\"meta\"" in top


def test_major_sections_use_the_same_gap():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "margin:24px 0 14px" in page
    assert "margin:32px" not in page
    assert "margin-bottom:24px" in page
