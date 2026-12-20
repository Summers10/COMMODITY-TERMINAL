"""The CFTC release date is the published calendar date, not a guessed Friday."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from scripts.fetch_cftc import parse_release_schedule, release_for_positions

ROOT = Path(__file__).resolve().parents[1]

# The 2026 table on CFTC's COT release-schedule page. Starred days are the holiday delays.
SCHEDULE = """
<p>The following is a tentative schedule of releases through 2026.</p>
<table>
<tr><td>January</td><td>05* 09 16 23 30</td></tr>
<tr><td>February</td><td>06 13 20 27</td></tr>
<tr><td>March</td><td>06 13 20 27</td></tr>
<tr><td>April</td><td>03 10 17 24</td></tr>
<tr><td>May</td><td>01 08 15 22 29</td></tr>
<tr><td>June</td><td>05 12 22* 26</td></tr>
<tr><td>July</td><td>06* 10 17 24 31</td></tr>
<tr><td>August</td><td>07 14 21 28</td></tr>
<tr><td>September</td><td>04 11 18 25</td></tr>
<tr><td>October</td><td>02 09 16 23 30</td></tr>
<tr><td>November</td><td>06 16* 20 30*</td></tr>
<tr><td>December</td><td>04 11 16 18 23 30</td></tr>
</table>
"""


def test_a_normal_tuesday_uses_the_listed_friday():
    releases = parse_release_schedule(SCHEDULE)
    assert release_for_positions(date(2026, 12, 8), releases) == date(2026, 12, 11)
    assert release_for_positions(date(2026, 12, 1), releases) == date(2026, 12, 4)


def test_a_holiday_week_uses_the_delayed_date_on_the_calendar():
    releases = parse_release_schedule(SCHEDULE)
    # June 19 2026 is a Friday holiday. The calendar releases that week on Monday 22.
    assert release_for_positions(date(2026, 6, 16), releases) == date(2026, 6, 22)
    assert release_for_positions(date(2026, 11, 24), releases) == date(2026, 11, 30)


def test_semiweekly_monday_and_wednesday_positions_use_the_listed_release():
    releases = parse_release_schedule(SCHEDULE)
    assert release_for_positions(date(2026, 12, 14), releases) == date(2026, 12, 16)
    assert release_for_positions(date(2026, 12, 16), releases) == date(2026, 12, 18)
    assert release_for_positions(date(2026, 12, 21), releases) == date(2026, 12, 23)


def test_two_year_schedule_tables_keep_each_year():
    page = """
    <p>tentative schedule of releases through 2027</p>
    <h3>2026 Release Schedule</h3>
    <table><tr><td>December</td><td>16</td><td>18</td></tr></table>
    <h3>2027 Release Schedule</h3>
    <table><tr><td>January</td><td>04*</td><td>06</td></tr></table>
    """
    releases = parse_release_schedule(page)
    assert date(2026, 12, 16) in releases
    assert date(2027, 1, 4) in releases
    assert date(2027, 12, 16) not in releases
    assert release_for_positions(date(2026, 12, 30), releases) == date(2027, 1, 4)


def test_an_unlisted_or_ambiguous_date_is_not_invented():
    releases = parse_release_schedule(SCHEDULE)
    assert release_for_positions(date(2026, 12, 29), releases) is None
    assert release_for_positions(date(2026, 12, 11), releases) is None
    assert release_for_positions(date(2026, 12, 8), releases + releases) is None
    assert parse_release_schedule("<p>no calendar</p>") == []


def test_saved_release_is_the_schedule_match_for_the_positions_date():
    book = json.loads((ROOT / "data" / "cftc_data.json").read_text())
    meta = book["_meta"]
    positions = date.fromisoformat(meta["positions_as_of"])
    latest = max(rec["rows"][-1][0][:10] for rec in book["codes"].values())
    assert meta["positions_as_of"] == latest
    expected = release_for_positions(positions, parse_release_schedule(SCHEDULE))
    assert meta["release_date"] == (expected.isoformat() if expected else None)
    assert meta["release_source"].startswith("https://www.cftc.gov/")


def test_the_header_and_print_view_share_the_positions_date():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "CFTC_DATA._meta.release_date" in page
    assert "function cftcAsOfText" in page
    assert page.count("cftcAsOfText()") >= 2
    assert "function cftcDash" in page
    assert "Source release: '+(rel ?" in page or "Source release: '+(rel " in page
    assert "cftcDash()" in page
