"""Exchange holiday calendars and first delivery days for Spreads carry.

ICE canola first delivery day is the first trading day of the delivery month.
CBOT and MIAX first delivery day is the first business day of the delivery month.
First notice dates are not used.

Published calendars:
- ICE Futures U.S. canola holiday calendars for 2026 and 2027, including the
  3 January 2028 New Year's Day observed date on the 2027 notice.
- CME Group Globex holiday schedules and settlement notices for 2026 and 2027,
  and the 2027 New Year's Eve notice that Monday 3 January 2028 is a settlement day.
- MIAX Futures holiday schedules for 2026 and 2027, and Minneapolis wheat
  trading calendars for 2027 and 2028.

Later years use the same published holiday rules until the exchange publishes
that year's calendar. CBOT's published rule observes a Saturday holiday on the
preceding Friday and a Sunday holiday on the following Monday, except where a
CME notice says otherwise.
"""
from __future__ import annotations

from datetime import date, timedelta

ICE = "ice"
CBOT = "cbot"
MIAX = "miax"

MARKET_CALENDAR = {
    "canola": ICE,
    "corn": CBOT,
    "soybeans": CBOT,
    "chicago_wheat": CBOT,
    "kc_wheat": CBOT,
    "minneapolis_wheat": MIAX,
    "soybean_meal": CBOT,
    "soybean_oil": CBOT,
    "oats": CBOT,
    "sugar": CBOT,
    "cotton": CBOT,
    "coffee": CBOT,
    "cocoa": CBOT,
    "wti": CBOT,
    "natural_gas": CBOT,
    "rbob": CBOT,
    "ulsd": CBOT,
    "live_cattle": CBOT,
    "lean_hogs": CBOT,
    "feeder_cattle": CBOT,
}

# Canola closures copied from the ICE Futures U.S. holiday notices.
ICE_PUBLISHED = {
    date(2026, 1, 1),
    date(2026, 2, 16),
    date(2026, 4, 3),
    date(2026, 5, 18),
    date(2026, 7, 1),
    date(2026, 8, 3),
    date(2026, 9, 7),
    date(2026, 9, 30),
    date(2026, 10, 12),
    date(2026, 11, 11),
    date(2026, 12, 25),
    date(2026, 12, 28),
    date(2027, 1, 1),
    date(2027, 2, 15),
    date(2027, 3, 26),
    date(2027, 5, 24),
    date(2027, 7, 1),
    date(2027, 8, 2),
    date(2027, 9, 6),
    date(2027, 9, 30),
    date(2027, 10, 11),
    date(2027, 11, 11),
    date(2027, 12, 24),
    date(2027, 12, 27),
    date(2028, 1, 3),
}

# Days CME said it will not derive a CBOT settlement. A CBOT business day is a
# day on which a settlement price is determined.
CBOT_PUBLISHED = {
    date(2026, 1, 1),
    date(2026, 1, 19),
    date(2026, 2, 16),
    date(2026, 4, 3),
    date(2026, 5, 25),
    date(2026, 6, 19),
    date(2026, 7, 3),
    date(2026, 9, 7),
    date(2026, 11, 26),
    date(2026, 12, 25),
    date(2027, 1, 1),
    date(2027, 1, 18),
    date(2027, 2, 15),
    date(2027, 3, 26),
    date(2027, 5, 31),
    date(2027, 6, 18),
    date(2027, 7, 5),
    date(2027, 9, 6),
    date(2027, 11, 25),
    date(2027, 12, 24),
}

# MIAX wheat closures from the 2026 and 2027 holiday schedules.
MIAX_PUBLISHED = {
    date(2026, 1, 1),
    date(2026, 1, 19),
    date(2026, 2, 16),
    date(2026, 4, 3),
    date(2026, 5, 25),
    date(2026, 6, 19),
    date(2026, 7, 3),
    date(2026, 9, 7),
    date(2026, 11, 26),
    date(2026, 12, 25),
    date(2027, 1, 1),
    date(2027, 1, 18),
    date(2027, 2, 15),
    date(2027, 3, 26),
    date(2027, 5, 31),
    date(2027, 6, 18),
    date(2027, 7, 5),
    date(2027, 9, 6),
    date(2027, 11, 25),
    date(2027, 12, 24),
}

# CME notice: Saturday 1 January 2028 is not observed, and Monday 3 January 2028
# is a settlement day. Friday 31 December 2027 stays open.
CBOT_OPEN_EXCEPTIONS = {date(2028, 1, 3)}
CBOT_CLOSED_EXCEPTIONS = set()


def easter_sunday(year):
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def nth_weekday(year, month, weekday, n):
    day = date(year, month, 1)
    day += timedelta(days=(weekday - day.weekday()) % 7)
    return day + timedelta(days=7 * (n - 1))


def last_weekday(year, month, weekday):
    if month == 12:
        day = date(year + 1, 1, 1) - timedelta(days=1)
    else:
        day = date(year, month + 1, 1) - timedelta(days=1)
    day -= timedelta(days=(day.weekday() - weekday) % 7)
    return day


def observe_cbot(day):
    if day.weekday() == 5:
        return day - timedelta(days=1)
    if day.weekday() == 6:
        return day + timedelta(days=1)
    return day


def observe_following_monday(day):
    if day.weekday() >= 5:
        return day + timedelta(days=(7 - day.weekday()))
    return day


def ice_rule_holidays(year):
    holidays = set()
    holidays.add(observe_following_monday(date(year, 1, 1)))
    holidays.add(nth_weekday(year, 2, 0, 3))
    holidays.add(easter_sunday(year) - timedelta(days=2))
    victoria = date(year, 5, 24)
    while victoria.weekday() != 0:
        victoria -= timedelta(days=1)
    holidays.add(victoria)
    holidays.add(observe_following_monday(date(year, 7, 1)))
    holidays.add(nth_weekday(year, 8, 0, 1))
    holidays.add(nth_weekday(year, 9, 0, 1))
    holidays.add(observe_following_monday(date(year, 9, 30)))
    holidays.add(nth_weekday(year, 10, 0, 2))
    holidays.add(observe_following_monday(date(year, 11, 11)))
    christmas = date(year, 12, 25)
    boxing = date(year, 12, 26)
    if christmas.weekday() == 5:
        holidays.add(date(year, 12, 24))
        holidays.add(date(year, 12, 27))
    elif christmas.weekday() == 6:
        holidays.add(date(year, 12, 27))
        holidays.add(date(year, 12, 28))
    else:
        holidays.add(christmas)
        holidays.add(observe_following_monday(boxing) if boxing.weekday() >= 5 else boxing)
    return holidays


def us_rule_holidays(year):
    holidays = {
        observe_cbot(date(year, 1, 1)),
        nth_weekday(year, 1, 0, 3),
        nth_weekday(year, 2, 0, 3),
        easter_sunday(year) - timedelta(days=2),
        last_weekday(year, 5, 0),
        observe_cbot(date(year, 6, 19)),
        observe_cbot(date(year, 7, 4)),
        nth_weekday(year, 9, 0, 1),
        nth_weekday(year, 11, 3, 4),
        observe_cbot(date(year, 12, 25)),
    }
    return holidays


def holidays_for(calendar, year):
    if calendar == ICE:
        published = {day for day in ICE_PUBLISHED if day.year == year}
        if year in (2026, 2027):
            return published
        if year == 2028:
            return ice_rule_holidays(year) | {date(2028, 1, 3)}
        return ice_rule_holidays(year)
    if calendar == MIAX:
        published = {day for day in MIAX_PUBLISHED if day.year == year}
        if year in (2026, 2027):
            return published
        return us_rule_holidays(year)
    published = {day for day in CBOT_PUBLISHED if day.year == year}
    if year in (2026, 2027):
        return published
    holidays = us_rule_holidays(year)
    holidays -= CBOT_OPEN_EXCEPTIONS
    holidays |= {day for day in CBOT_CLOSED_EXCEPTIONS if day.year == year}
    if year == 2028:
        holidays.discard(date(2027, 12, 31))
        holidays.discard(date(2028, 1, 1))
    return holidays


def is_business_day(day, calendar):
    if day.weekday() >= 5:
        return False
    return day not in holidays_for(calendar, day.year)


def snapshot_is_session(market_id, day):
    """True when the snapshot date is a trading day for that market."""
    if isinstance(day, str):
        day = date.fromisoformat(day)
    if day.weekday() >= 5:
        return False
    calendar = MARKET_CALENDAR.get(market_id)
    if not calendar:
        return True
    return is_business_day(day, calendar)


def first_delivery_day(market_id, year, month):
    calendar = MARKET_CALENDAR[market_id]
    day = date(year, month, 1)
    while not is_business_day(day, calendar):
        day += timedelta(days=1)
        if day.month != month:
            raise ValueError(f"no business day in {year}-{month:02d} for {market_id}")
    return day
