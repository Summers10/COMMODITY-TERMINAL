"""The DST first-run gate keeps the local minute and skips the early UTC slot."""
from datetime import datetime
from zoneinfo import ZoneInfo

from scripts.release_gate import should_run

ET = "America/New_York"
CFTC_SUMMER = "31 19 * * 3,5"
CFTC_WINTER = "31 20 * * 3,5"
RULES = {CFTC_SUMMER: "15:31", CFTC_WINTER: "15:31"}


def test_manual_and_retry_runs_always_proceed():
    now = datetime(2026, 1, 7, 19, 31, tzinfo=ZoneInfo("UTC"))
    assert should_run("workflow_dispatch", "", RULES, ET, now)[0] is True
    assert should_run("schedule", "15 21 * * 3,5", RULES, ET, now)[0] is True


def test_winter_skips_the_summer_utc_slot_and_keeps_the_winter_slot():
    summer_slot = datetime(2026, 1, 7, 19, 31, tzinfo=ZoneInfo("UTC"))
    winter_slot = datetime(2026, 1, 7, 20, 31, tzinfo=ZoneInfo("UTC"))
    assert should_run("schedule", CFTC_SUMMER, RULES, ET, summer_slot)[0] is False
    assert should_run("schedule", CFTC_WINTER, RULES, ET, winter_slot)[0] is True


def test_summer_keeps_the_summer_utc_slot():
    summer_slot = datetime(2026, 7, 8, 19, 31, tzinfo=ZoneInfo("UTC"))
    winter_slot = datetime(2026, 7, 8, 20, 31, tzinfo=ZoneInfo("UTC"))
    assert should_run("schedule", CFTC_SUMMER, RULES, ET, summer_slot)[0] is True
    # The winter UTC slot is an hour later in summer, so it stays as a backup.
    assert should_run("schedule", CFTC_WINTER, RULES, ET, winter_slot)[0] is True


def test_a_delayed_early_slot_runs_once_local_time_has_reached_the_minute():
    delayed = datetime(2026, 1, 7, 20, 40, tzinfo=ZoneInfo("UTC"))
    assert should_run("schedule", CFTC_SUMMER, RULES, ET, delayed)[0] is True
