"""Parsers for published NASS text, WASDE text, and EIA weekly workbooks.

No network. A cell the report does not print stays None.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

# US statutory bushel. NASS prints short tons and the bushel equivalent.
SOY_LB_PER_BU = 60
LB_PER_SHORT_TON = 2000

MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}


def soy_tons_to_million_bu(tons):
    if tons is None:
        return None
    return tons * LB_PER_SHORT_TON / SOY_LB_PER_BU / 1_000_000


def _num_token(tok):
    if tok is None:
        return None
    s = str(tok).strip()
    if s in ("", "-", "–") or s.startswith("("):
        return None
    return float(s.replace(",", ""))


def slots(text):
    """Numbers and withheld tokens, in order. Footnote markers like 3/ are not values."""
    out = []
    for tok in re.findall(r"\([A-Za-z]+\)|-?[\d,]+(?:\.\d+)?", text or ""):
        if re.fullmatch(r"\d+/", tok):
            continue
        out.append(_num_token(tok))
    return out


def release_date(text):
    m = re.search(
        r"Released\s+([A-Z][a-z]+)\s+(\d{1,2}),\s+(\d{4})",
        text,
    )
    if not m:
        return None
    month = MONTHS.get(m.group(1).lower())
    if not month:
        return None
    return f"{int(m.group(3)):04d}-{month:02d}-{int(m.group(2)):02d}"


def _periods(line):
    found = re.findall(
        r"(January|February|March|April|May|June|July|August|September|"
        r"October|November|December)\s+(\d{4})",
        line,
        re.I,
    )
    return [f"{int(y):04d}-{MONTHS[name.lower()]:02d}" for name, y in found]


def _quarter_periods(line):
    """'July - September 2025' -> period keyed by the quarter-end month."""
    found = re.findall(
        r"(January|February|March|April|May|June|July|August|September|"
        r"October|November|December)\s*-\s*"
        r"(January|February|March|April|May|June|July|August|September|"
        r"October|November|December)\s+(\d{4})",
        line,
        re.I,
    )
    out = []
    for _start, end, year in found:
        out.append(f"{int(year):04d}-{MONTHS[end.lower()]:02d}")
    return out


def _label(left):
    text = re.sub(r"\.+", " ", left)
    text = re.sub(r"\s+", " ", text).strip(" :")
    text = re.sub(
        r"\b(1,000 pounds|1,000 bushels|1,000 cwt|pounds|bushels|tons|cwt)\b",
        "",
        text,
        flags=re.I,
    )
    return re.sub(r"\s+", " ", text).strip(" .")


def _row(line):
    if ":" not in line:
        return None
    left, right = line.rsplit(":", 1)
    label = _label(left).lower()
    if not label:
        return None
    values = slots(right)
    if not values:
        return None
    return label, values


def _section(text, start, end):
    i = text.find(start)
    if i < 0:
        return ""
    j = text.find(end, i + len(start))
    return text[i:] if j < 0 else text[i:j]


def _table_rows(section):
    """Yield (periods, label, values) using the latest header of month columns."""
    periods = []
    for line in section.splitlines():
        quarters = _quarter_periods(line)
        months = _periods(line)
        # Header years are numbers, so a header is detected from the month names.
        if len(quarters) >= 2:
            periods = quarters
            continue
        if len(months) >= 2:
            periods = months
            continue
        parsed = _row(line)
        if parsed and periods:
            yield periods, parsed[0], parsed[1]


def _take(section, wanted):
    """wanted: label -> key. First match wins. Values aligned to the header periods."""
    out = {}
    order = []
    for periods, label, values in _table_rows(section):
        key = wanted.get(label)
        if not key or key in out:
            continue
        if len(values) < len(periods):
            continue
        out[key] = list(zip(periods, values[: len(periods)]))
        order.append(key)
    return out


SOY_WANTED = {
    "soybeans crushed": "crush_tons",
    "crude oil produced": "oil_klb",
    "cake and meal produced": "meal_tons",
    "cake and meal on hand end of month": "meal_stocks_tons",
    "crude oil on hand end of month": "oil_stocks_klb",
}


def parse_fats_oils(text):
    """US soybean crush block from one Fats and Oils release. None if the block is absent."""
    section = _section(
        text,
        "Soybean Crushing, Production, Consumption and Stocks - United States",
        "Soybean Crushing - Regional",
    )
    if not section:
        return None
    rows = _take(section, SOY_WANTED)
    if "crush_tons" not in rows:
        return None
    return {"release": release_date(text), "rows": rows}


def parse_grain_crushings(text):
    section = _section(
        text,
        "Dry and Wet Mill, Corn Consumed",
        "Dry and Wet Mill, Co-products",
    )
    if not section:
        return None
    rows = _take(section, {"fuel alcohol": "fuel_alcohol_kbu"})
    if "fuel_alcohol_kbu" not in rows:
        return None
    return {"release": release_date(text), "rows": rows}


def absorb(store, parsed):
    """Keep the value from the latest release that printed each month."""
    if not parsed:
        return
    release = parsed.get("release") or ""
    for key, pairs in parsed["rows"].items():
        bucket = store.setdefault(key, {})
        for period, value in pairs:
            if value is None or not period:
                continue
            prev = bucket.get(period)
            if prev is None or release >= prev["release"]:
                bucket[period] = {"value": value, "release": release}


def months_in_span(start_year, start_month, end_month):
    """Months from start_month of start_year through end_month.

    end_month >= start_month stays in start_year. An earlier end_month
    finishes in the next calendar year (September through August).
    """
    out = []
    y, m = start_year, start_month
    while True:
        out.append(f"{y:04d}-{m:02d}")
        done = m == end_month and (
            (end_month >= start_month and y == start_year)
            or (end_month < start_month and y == start_year + 1)
        )
        if done:
            return out
        m += 1
        if m == 13:
            m, y = 1, y + 1
        if len(out) > 18:
            raise ValueError("month span did not close")


def _sum_months(series, periods):
    total = 0.0
    for p in periods:
        cell = series.get(p)
        if not cell or cell.get("value") is None:
            return None
        total += cell["value"]
    return total


def pace_vs_forecast(series, latest_period, forecast, start_month=9, n_years=5):
    """Implied full year from the share of the year done by this month.

    The share is the published year-to-date divided by that year's published
    full-year total, averaged over up to five complete marketing years.
    A missing month is left missing. Nothing is filled in.
    """
    if not latest_period or not series:
        return None
    end_y, end_m = (int(p) for p in latest_period.split("-"))
    my_start = end_y if end_m >= start_month else end_y - 1
    ytd_months = months_in_span(my_start, start_month, end_m)
    ytd = _sum_months(series, ytd_months)
    full_end = 12 if start_month == 1 else start_month - 1
    shares = []
    used = []
    for back in range(1, 12):
        year = my_start - back
        full = _sum_months(series, months_in_span(year, start_month, full_end))
        same = _sum_months(series, months_in_span(year, start_month, end_m))
        if full and same is not None and full != 0:
            shares.append(same / full)
            used.append(f"{year}/{str(year + 1)[-2:]}")
        if len(shares) == n_years:
            break
    avg = sum(shares) / len(shares) if shares else None
    implied = (ytd / avg) if (ytd is not None and avg) else None
    pct = (ytd / forecast) if (ytd is not None and forecast) else None
    return {
        "latest_period": latest_period,
        "my": f"{my_start}/{str(my_start + 1)[-2:]}",
        "ytd": ytd,
        "ytd_months": ytd_months,
        "forecast": forecast,
        "pct_of_forecast": pct,
        "avg_share": avg,
        "share_years": used,
        "implied": implied,
        "vs_forecast": (implied - forecast) if (implied is not None and forecast is not None) else None,
    }


def _line_values(line):
    cleaned = re.sub(r"(?<!\d)\d+/", "", line)
    return [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*\.?\d*", cleaned)]


def _find_line(text, label):
    for line in text.splitlines():
        if label in line:
            return line
    return ""


def _block(text, start, stops):
    i = text.find(start)
    if i < 0:
        return ""
    j = len(text)
    for stop in stops:
        k = text.find(stop, i + len(start))
        if k > i:
            j = min(j, k)
    return text[i:j]


def parse_wasde_us(text):
    """Current-month US corn and soybean lines from a WASDE text file."""
    head = re.search(r"WASDE\s*-\s*(\d+)", text)
    month = re.search(
        r"WASDE\s*-\s*\d+\s*-\s*\d+\s+(January|February|March|April|May|June|"
        r"July|August|September|October|November|December)\s+(\d{4})",
        text,
    )
    corn = _block(text, "\nCORN\n", ["\nSORGHUM", "\nOATS", "\nBARLEY", "WASDE -"])
    # The corn header is a line of its own. Fall back if the file uses spaces.
    if not corn:
        m = re.search(r"(?m)^CORN\s*$", text)
        if m:
            corn = _block(text[m.start():], "CORN", ["SORGHUM", "OATS", "BARLEY"])
    soy = _block(
        text,
        "U.S. Soybeans and Products Supply and Use",
        ["SOYBEAN OIL", "U.S. Sugar"],
    )
    oil = _block(text, "SOYBEAN OIL", ["SOYBEAN MEAL"])
    meal = _block(text, "SOYBEAN MEAL", ["U.S. Sugar", "WASDE -"])

    def current(block, label):
        vals = _line_values(_find_line(block, label))
        if len(vals) < 2:
            return None, None
        return vals[-1], vals[-2]

    corn_yield, corn_yield_prior = current(corn, "Yield per Harvested Acre")
    corn_area, _ = current(corn, "Area Harvested")
    ethanol, ethanol_prior = current(corn, "Ethanol & by-products")
    soy_yield, soy_yield_prior = current(soy, "Yield per Harvested Acre")
    soy_area, _ = current(soy, "Area Harvested")
    crush, crush_prior = current(soy, "Crushings")
    oil_prod, oil_prior = current(oil, "Production")
    meal_prod, meal_prior = current(meal, "Production")
    if crush is None or ethanol is None:
        raise ValueError("WASDE US crush or ethanol line was not found")
    return {
        "wasde": int(head.group(1)) if head else None,
        "month": month.group(1) if month else None,
        "year": int(month.group(2)) if month else None,
        "corn_yield_bu": corn_yield,
        "corn_yield_prior_bu": corn_yield_prior,
        "corn_area_m_ac": corn_area,
        "ethanol_m_bu": ethanol,
        "ethanol_prior_m_bu": ethanol_prior,
        "soy_yield_bu": soy_yield,
        "soy_yield_prior_bu": soy_yield_prior,
        "soy_area_m_ac": soy_area,
        "crush_m_bu": crush,
        "crush_prior_m_bu": crush_prior,
        "oil_m_lb": oil_prod,
        "oil_prior_m_lb": oil_prior,
        "meal_k_st": meal_prod,
        "meal_prior_k_st": meal_prior,
    }


def parse_state_production(text, title_prefix):
    """Latest year of state production from a Crop Production annual table.

    The continued page prints yield and production side by side. Production
    is the second trio of years. (NA) stays missing.
    """
    lines = text.splitlines()
    start = None
    for i in range(len(lines)):
        blob = " ".join(lines[i:i + 4])
        if title_prefix in blob and "(continued)" in blob and "1,000 bushels" in " ".join(lines[i:i + 12]):
            start = i
    if start is None:
        raise ValueError(f"state production table not found for {title_prefix}")
    years = []
    for line in lines[start:start + 12]:
        found = [int(y) for y in re.findall(r"\b(20\d{2})\b", line)]
        if len(found) >= 6:
            years = found
            break
    if len(years) < 6:
        raise ValueError("state production years were not on the header")
    prod_years = years[3:6]
    latest_i = 5  # six slots: three yields, three production
    rows = {}
    for line in lines[start:start + 80]:
        if line.startswith("See footnote") or (line.startswith("---") and rows):
            break
        m = re.match(r"\s*([A-Za-z][A-Za-z ]*?)\s*(?:\d+/)?\s*\.+:\s*(.*)", line)
        if not m:
            continue
        name = re.sub(r"\s+", " ", m.group(1)).strip()
        vals = slots(m.group(2))
        if len(vals) <= latest_i:
            continue
        rows[name] = {"year": prod_years[-1], "production_k_bu": vals[latest_i]}
    if "United States" not in rows or rows["United States"]["production_k_bu"] is None:
        raise ValueError("United States production total was not in the state table")
    return {"years": prod_years, "rows": rows}



def eia_weekly_column(book, sourcekey):
    """Rows of (date, value) for one weekly source key. Dates are ISO Fridays."""
    sheet = book.sheet_by_index(1)
    header = [sheet.cell_value(1, c) for c in range(sheet.ncols)]
    if sourcekey not in header:
        raise ValueError(f"{sourcekey} not in {header}")
    col = header.index(sourcekey)
    rows = []
    for r in range(3, sheet.nrows):
        raw = sheet.cell_value(r, 0)
        val = sheet.cell_value(r, col)
        if not isinstance(raw, (int, float)):
            continue
        if val == "" or val is None:
            value = None
        else:
            value = float(val)
        day = datetime(1899, 12, 30) + timedelta(days=int(raw))
        rows.append((day.date().isoformat(), value))
    if not rows or rows[-1][1] is None:
        raise ValueError(f"{sourcekey} has no latest value")
    return rows


def week_value(rows, iso):
    for day, value in rows:
        if day == iso:
            return value
    return None


def add_days(iso, n):
    return (datetime.strptime(iso, "%Y-%m-%d") + timedelta(days=n)).date().isoformat()


def eia_changes(rows):
    """Latest week versus the prior published week and the week 52 weeks earlier."""
    published = [(d, v) for d, v in rows if v is not None]
    if len(published) < 2:
        return None
    latest, value = published[-1]
    prior_d, prior = published[-2]
    year_ago = week_value(rows, add_days(latest, -364))
    last4 = [v for _d, v in published[-4:]]
    avg4 = sum(last4) / len(last4) if len(last4) == 4 else None
    return {
        "week": latest,
        "value": value,
        "prior_week": prior_d,
        "prior": prior,
        "wow": value - prior,
        "year_ago_week": add_days(latest, -364),
        "year_ago": year_ago,
        "yoy": None if year_ago is None else value - year_ago,
        "avg4": avg4,
    }


def weeks_ending_in(rows, year, month):
    prefix = f"{year:04d}-{month:02d}"
    return [(d, v) for d, v in rows if d.startswith(prefix) and v is not None]

