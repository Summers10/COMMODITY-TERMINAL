"""Parse the published WASDE PDF text. No country summing.

World and U.S. supply figures are read from the WASDE tables. A value the
report does not print is left absent. Callers must not fill those gaps.
"""
from __future__ import annotations

import re


def flatten(text: str) -> str:
    text = text.replace("filler", " ")
    text = text.replace("\u00a0", " ")
    return re.sub(r"\s+", " ", text)


def _f(raw: str) -> float:
    return float(raw.replace(",", ""))


def _kt(raw: str) -> int:
    """Million metric tons (or million bales) as printed -> thousand units."""
    return int(round(_f(raw) * 1000))


_FIVE = r"([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+)"
# The two projection columns are the previous month and the current month.
# WASDE renames them each release (Sep/Oct, then Oct/Nov), so the month is not fixed.
_MON = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
    r"Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
)
_WHEAT_TAIL = (
    rf"2024/25 {_FIVE} 2025/26 \(Est.\) {_FIVE} "
    rf"2026/27 \(Proj.\) {_MON} {_FIVE} (?:2026/27 \(Proj.\) )?{_MON} {_FIVE}"
)


def _five_rows(groups):
    """pr, ts, ex, dc, es for 2024, 2025, the prior month, and the current month.

    Keys 'sep' and 'oct' are the prior and current columns. The names stay so
    older callers keep working after WASDE rolls the month labels.
    """
    keys = ("pr", "ts", "ex", "dc", "es")
    labels = ("2024", "2025", "sep", "oct")
    out = {}
    for i, label in enumerate(labels):
        chunk = groups[i * 5:(i + 1) * 5]
        out[label] = {k: _kt(v) for k, v in zip(keys, chunk)}
    out["prior"] = out["sep"]
    out["current"] = out["oct"]
    return out


def _parse_wheat_block(block: str):
    m = re.search(rf"Wheat {_WHEAT_TAIL}", block)
    if not m:
        return None
    return _five_rows(m.groups())


def _corn_like(flat: str, anchor: str, n_hist_groups: int):
    """Corn/soy world rows: 7 numbers (bs, pr, im, feed_or_crush, dc, ex, es)."""
    return None


_SECTION_TITLES = (
    ("Wheat", "World Wheat Supply and Use", "grain7"),
    ("Corn", "World Corn Supply and Use", "grain7"),
    ("Soybeans", "World Soybean Supply and Use", "grain7"),
    ("Soybean Meal", "World Soybean Meal Supply and Use", "oil6"),
    ("Soybean Oil", "World Soybean Oil Supply and Use", "oil6"),
    ("Cotton", "World Cotton Supply and Use", "cotton7"),
)
_SKIP_REGION = (
    "world less", "total foreign", "major exporter", "major importer",
    "selected other", "central asia", "afr. fr", "s. hemis", "n. africa",
    "sel. mideast", "southeast asia", "north africa", "selected mideast",
)
_MONTH_WORD = re.compile(
    r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b",
    re.I,
)
_CELL = re.compile(r"^-?[\d,]+\.\d+$|^-?[\d,]+$")
_FOOT = re.compile(r"^\d+/$")


def _region_name(name: str):
    if not name or _MONTH_WORD.match(name):
        return None
    low = name.lower()
    if any(low.startswith(prefix) for prefix in _SKIP_REGION):
        return None
    if not re.match(r"^[A-Za-z]", name):
        return None
    return name


def _balance_groups(line: str, kind: str):
    """Name plus each month's cells.

    A 3/ glued to the name is the row's footnote, not a blank cell. A footnote
    after the numbers have started is a cell the report does not print. The PDF
    puts the first month on the name line and the second month on the next line.
    The text file puts the name on its own line and both months underneath.
    """
    parts = line.strip().split()
    name, i = [], 0
    while i < len(parts) and not (_MONTH_WORD.match(parts[i]) or _CELL.match(parts[i])):
        if not _FOOT.match(parts[i]):
            name.append(parts[i])
        i += 1
    groups, current = [], None

    def close():
        nonlocal current
        if current is None:
            return
        groups.append(_fields_from_cells(kind, current))
        current = None

    while i < len(parts):
        part = parts[i]
        i += 1
        if _MONTH_WORD.match(part):
            close()
            current = []
            continue
        if current is None:
            current = []
        if _FOOT.match(part):
            current.append(None)
        elif _CELL.match(part):
            current.append(part)
    close()
    return " ".join(name).strip(" ."), groups


def _fields_from_cells(kind: str, cells):
    if kind == "oil6":
        keys = ("bs", "pr", "im", "dc", "ex", "es")
    elif kind == "cotton7":
        keys = ("bs", "pr", "im", "dc", "ex", "loss", "es")
    else:
        keys = ("bs", "pr", "im", "fd", "dc", "ex", "es")
    if len(cells) != len(keys):
        return None
    out = {}
    for key, raw in zip(keys, cells):
        if key == "fd" or raw is None:
            continue
        out[key] = _kt(raw)
    return out


def parse_printed_regions(text: str) -> dict:
    """Country and world rows from the detailed WASDE supply tables.

    A footnote marker such as 3/ is a cell the report does not print.
    Aggregate rows (World less China, Major Exporters, and the like) are skipped.
    """
    marks = []
    for comm, title, kind in _SECTION_TITLES:
        start = 0
        while True:
            at = text.find(title, start)
            if at < 0:
                break
            marks.append((at, comm, title, kind))
            start = at + len(title)
    marks.sort()
    out = {}
    for i, (at, comm, title, kind) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        # A continued page repeats the same title. Keep reading until a different one.
        if i + 1 < len(marks) and marks[i + 1][1] == comm:
            end = marks[i + 1][0]
        chunk = text[at:end]
        year = None
        pair = False
        pending = None
        first = None
        bag = out.setdefault(comm, {})

        def store(name, role, fields):
            if not fields:
                return
            slot = bag.setdefault(name, {})
            if role == "prior":
                slot.setdefault("prior", {}).update(fields)
            elif role == "current":
                slot.setdefault("2026", {}).update(fields)
            elif year:
                slot.setdefault(year, {}).update(fields)

        def finish_pair():
            nonlocal pending, first
            if pending and first:
                store(pending, "current", first)
            pending, first = None, None

        for raw in chunk.splitlines():
            line = raw.strip()
            if not line or line.startswith("=") or line.startswith("WASDE"):
                continue
            if "Supply and Use" in line and title not in line:
                break
            if "2024/25" in line and "World" not in line and "United" not in line:
                finish_pair()
                year, pair = "2024", False
            elif "2025/26" in line and "Proj" not in line:
                finish_pair()
                year, pair = "2025", False
            elif "2026/27" in line and "Proj" in line:
                finish_pair()
                year, pair = "2026", True
            label, groups = _balance_groups(line, kind)
            groups = [g for g in groups if g]
            if not pair:
                region = _region_name(label)
                if region and groups and year:
                    store(region, "year", groups[0])
                continue
            if label:
                region = _region_name(label)
                # World Less China and the other aggregates are not countries.
                # Dropping them also drops the month line that follows, so that
                # December is not stored as the World row.
                if region is None:
                    finish_pair()
                    continue
                finish_pair()
                if len(groups) >= 2:
                    store(region, "prior", groups[0])
                    store(region, "current", groups[-1])
                elif len(groups) == 1:
                    pending, first = region, groups[0]
                else:
                    pending, first = region, None
                continue
            if not groups or not pending:
                continue
            if first is None:
                first = groups[0]
                continue
            store(pending, "prior", first)
            store(pending, "current", groups[0])
            pending, first = None, None
        finish_pair()
    return out


def parse_wasde(text: str) -> dict:
    regions = parse_printed_regions(text)
    flat = flatten(text)
    grains_at = flat.find("World and U.S. Supply and Use for Grains")
    if grains_at < 0:
        raise ValueError("WASDE grains supply table not found")
    us_at = flat.find("United States", grains_at + 40)
    world_block = flat[grains_at:us_at]
    # US wheat sits immediately after the United States header, before Foreign.
    foreign_at = flat.find("Total foreign is equal to world minus United States", us_at)
    us_block = flat[us_at:foreign_at if foreign_at > us_at else us_at + 4000]

    wheat_world = _parse_wheat_block(world_block)
    wheat_us = _parse_wheat_block(us_block)
    if not wheat_world or wheat_world["current"]["pr"] < 700_000:
        raise ValueError("WASDE world wheat production was not read")
    if not wheat_us:
        raise ValueError("WASDE U.S. wheat balance was not read")

    corn = _parse_corn(flat)
    soy = _parse_soy(flat)
    oil = _parse_soyoil(flat)
    meal = _parse_soymeal(flat)
    cotton = _parse_cotton(flat)
    sugar_us = parse_us_sugar(text)
    beef = _parse_beef(flat)
    steers = _parse_steer_price(flat)
    ident = re.search(r"WASDE - (\d+)", flat)
    dated = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December) (\d{1,2}), (\d{4})", flat)

    return {
        "wasde_number": ident.group(1) if ident else None,
        "dated": dated.group(0) if dated else None,
        "wheat_world": wheat_world,
        "wheat_us": wheat_us,
        "corn": corn,
        "soy": soy,
        "soyoil": oil,
        "soymeal": meal,
        "cotton": cotton,
        "sugar_us": sugar_us,
        "beef": beef,
        "steer_price": steers,
        "regions": regions,
    }


def _seven(groups):
    keys = ("bs", "pr", "im", "fd", "dc", "ex", "es")
    return {k: _kt(v) for k, v in zip(keys, groups)}


def _parse_corn(flat: str):
    start = flat.find("World Corn Supply and Use")
    chunk = flat[start:start + 12000] if start >= 0 else ""
    hist = re.search(
        r"World 3/ ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ",
        chunk,
    )
    y_at = chunk.find("2025/26 Est.")
    y2526 = re.search(
        r"World 3/ ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ",
        chunk[y_at:],
    ) if y_at >= 0 else None
    seven = r"([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+)"
    cur = re.search(
        rf"World Corn Supply and Use 1/ \(Cont(?:'|i)?d\.\).*?World 3/ {_MON} {seven} {_MON} {seven}",
        flat,
    )
    us = re.search(
        rf"World Corn Supply and Use 1/ \(Cont(?:'|i)?d\.\).*?United States {_MON} {seven} {_MON} {seven}",
        flat,
    )
    if not (hist and y2526 and cur and us):
        raise ValueError("WASDE world/U.S. corn table was not read")
    return {
        "2024": _seven(hist.groups()),
        "2025": _seven(y2526.groups()),
        "sep": _seven(cur.groups()[:7]),
        "oct": _seven(cur.groups()[7:]),
        "us_sep": _seven(us.groups()[:7]),
        "us_oct": _seven(us.groups()[7:]),
    }


def _parse_soy(flat: str):
    seven = r"([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+)"
    cur = re.search(
        rf"World Soybean Supply and Use.*?2026/27 Proj\..*?World 2/ {_MON} {seven} {_MON} {seven}",
        flat,
    )
    us = re.search(
        rf"World Soybean Supply and Use.*?2026/27 Proj\..*?United States {_MON} {seven} {_MON} {seven}",
        flat,
    )
    y2425 = re.search(
        r"World Soybean Supply and Use.*?World 2/ ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ",
        flat,
    )
    y2526_at = flat.find("2025/26 Est. World 2/", flat.find("World Soybean Supply and Use"))
    y2526_nums = re.findall(r"[\d,]+\.\d+", flat[y2526_at:y2526_at + 280])[:7] if y2526_at >= 0 else []
    y2526 = type("M", (), {"groups": lambda self: tuple(y2526_nums)})() if len(y2526_nums) == 7 else None
    if not (cur and us and y2425 and y2526):
        raise ValueError("WASDE soybean table was not read")
    return {
        "2024": _seven(y2425.groups()),
        "2025": _seven(y2526.groups()),
        "sep": _seven(cur.groups()[:7]),
        "oct": _seven(cur.groups()[7:]),
        "us_sep": _seven(us.groups()[:7]),
        "us_oct": _seven(us.groups()[7:]),
    }


def _six(groups):
    keys = ("bs", "pr", "im", "dc", "ex", "es")
    return {k: _kt(v) for k, v in zip(keys, groups)}


def _parse_soyoil(flat: str):
    six = r"([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+)"
    cur = re.search(
        rf"World Soybean Oil Supply and Use.*?World 2/ {_MON} {six} {_MON} {six}",
        flat,
    )
    us = re.search(
        rf"World Soybean Oil Supply and Use.*?2026/27 Proj\..*?United States {_MON} {six} {_MON} {six}",
        flat,
    )
    if not (cur and us):
        raise ValueError("WASDE soybean oil table was not read")
    return {
        "sep": _six(cur.groups()[:6]),
        "oct": _six(cur.groups()[6:]),
        "us_sep": _six(us.groups()[:6]),
        "us_oct": _six(us.groups()[6:]),
    }


def _parse_soymeal(flat: str):
    """Soybean meal world table, if this edition prints one. None when it does not."""
    if "World Soybean Meal Supply and Use" not in flat and "World Soybean Meal" not in flat:
        return None
    six = r"([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+) ([\d,.]+)"
    cur = re.search(
        rf"World Soybean Meal Supply and Use.*?World 2/ {_MON} {six} {_MON} {six}",
        flat,
    )
    if not cur:
        return None
    return {"sep": _six(cur.groups()[:6]), "oct": _six(cur.groups()[6:])}


def _parse_cotton(flat: str):
    m = re.search(
        r"Supply and Use for Cotton.*?World 2024/25 "
        rf"{_FIVE} 2025/26 \(Est.\) {_FIVE} 2026/27 \(Proj.\) {_MON} {_FIVE} (?:2026/27 \(Proj.\) )?{_MON} {_FIVE}",
        flat,
    )
    us = re.search(
        r"Supply and Use for Cotton.*?United States 2024/25 "
        rf"{_FIVE} 2025/26 \(Est.\) {_FIVE} 2026/27 \(Proj.\) {_MON} {_FIVE} (?:2026/27 \(Proj.\) )?{_MON} {_FIVE}",
        flat,
    )
    if not (m and us):
        raise ValueError("WASDE cotton table was not read")
    return {"world": _five_rows(m.groups()), "us": _five_rows(us.groups())}


def _lbs(raw: str) -> int:
    return int(round(_f(raw)))


# WASDE prints U.S. sugar in 1,000 short tons, raw value. The stored sheet is
# 1,000 MT. The November figures already on the sheet used this factor.
SUGAR_STRV_TO_MT = 0.90718474
_SUGAR_ROWS = (
    ("Beginning Stocks", "bs"),
    ("Production", "pr"),
    ("Imports", "im"),
    ("Total Supply", "ts"),
    ("Exports", "ex"),
    ("Deliveries", "dc"),
    ("Ending Stocks", "es"),
)


def sugar_mt(short_tons: float) -> int:
    """1,000 short tons, raw value, to 1,000 MT, nearest thousand."""
    return int(round(float(short_tons) * SUGAR_STRV_TO_MT))


def parse_us_sugar(text: str) -> dict:
    """U.S. Sugar Supply and Use. Domestic use is the printed deliveries line."""
    start = text.find("U.S. Sugar Supply and Use")
    if start < 0:
        raise ValueError("WASDE U.S. sugar table was not read")
    end = text.find("Mexico Sugar", start)
    chunk = text[start:end if end > start else start + 2500]
    cols = {key: [] for _, key in _SUGAR_ROWS}
    for label, key in _SUGAR_ROWS:
        match = re.search(
            rf"(?m)^{re.escape(label)}(?:\s+\d+/)?\s+([\d,]+)\s+([\d,]+)\s+([\d,]+)\s+([\d,]+)\s*$",
            chunk,
        )
        if not match:
            raise ValueError(f"WASDE U.S. sugar line {label} was not read")
        cols[key] = [sugar_mt(_f(raw)) for raw in match.groups()]
    out = {}
    for i, year in enumerate(("2024", "2025", "sep", "oct")):
        out[year] = {key: cols[key][i] for _, key in _SUGAR_ROWS}
    return out


def _sugar_matches(stored: dict, converted: dict) -> bool:
    """True only when every stored balance cell is the same converted WASDE line."""
    if not stored or not converted:
        return False
    for key in ("bs", "pr", "im", "ts", "dc", "ex", "es"):
        if stored.get(key) is None or converted.get(key) is None:
            return False
        if stored[key] != converted[key]:
            return False
    return True


def _parse_beef(flat: str):
    m = re.search(
        r"Beef 2025 ([\d,]+) ([\d,]+) ([\d,]+) ([\d,]+) ([\d,]+) ([\d,]+) ([\d,]+) ([\d.]+) "
        rf"2026 Proj\. {_MON} ([\d,]+) ([\d,]+) ([\d,]+) ([\d,]+) ([\d,]+) ([\d,]+) ([\d,]+) ([\d.]+) "
        rf"{_MON} ([\d,]+) ([\d,]+) ([\d,]+) ([\d,]+) ([\d,]+) ([\d,]+) ([\d,]+) ([\d.]+)",
        flat,
    )
    if not m:
        raise ValueError("WASDE beef supply table was not read")
    g = m.groups()
    keys = ("bs", "pr", "im", "ts", "ex", "es", "dc", "per_capita")

    def row(offset):
        vals = {}
        for i, k in enumerate(keys):
            raw = g[offset + i]
            vals[k] = _f(raw) if k == "per_capita" else _lbs(raw)
        return vals

    prior, current = row(8), row(16)
    return {"2025": row(0), "sep": prior, "oct": current, "prior": prior, "current": current}


def _parse_steer_price(flat: str):
    """Annual 5-area steer price. The two columns are the prior month and this month."""
    m = re.search(
        rf"Annual {_MON} Proj\. ([\d.]+) [\d.]+ [\d.]+ [\d.]+ [\d.]+ [\d.]+ {_MON} Proj\. ([\d.]+)",
        flat,
    )
    if not m:
        return None
    prior, current = _f(m.group(1)), _f(m.group(2))
    return {"sep": prior, "oct": current, "prior": prior, "current": current, "unit": "$/cwt",
            "note": "WASDE annual 5-area direct steer price, total all grades"}


def attach_official_us_units(result: dict, prior: dict, text: str) -> None:
    """U.S. area and yield printed in the WASDE bushel tables."""
    flat = flatten(text)
    wheat = re.search(
        r"U\.S\. Wheat Supply and Use.*?Area Harvested ([\d.]+) ([\d.]+) ([\d.]+) ([\d.]+) "
        r".*?Yield per Harvested Acre ([\d.]+) ([\d.]+) ([\d.]+) ([\d.]+)",
        flat,
    )
    corn = re.search(
        rf"CORN {_MON} {_MON} (?:Filler )*Million Acres Area Planted [\d.]+ [\d.]+ [\d.]+ [\d.]+ "
        r"Area Harvested ([\d.]+) ([\d.]+) ([\d.]+) ([\d.]+) (?:Filler )*Bushels "
        r"Yield per Harvested Acre ([\d.]+) ([\d.]+) ([\d.]+) ([\d.]+)",
        flat,
    )
    soy = re.search(
        rf"SOYBEANS {_MON} {_MON} (?:Filler )*Million Acres Area Planted [\d.]+ [\d.]+ [\d.]+ [\d.]+ "
        r"Area Harvested ([\d.]+) ([\d.]+) ([\d.]+) ([\d.]+) (?:Filler )*Bushels "
        r"Yield per Harvested Acre ([\d.]+) ([\d.]+) ([\d.]+) ([\d.]+)",
        flat,
    )

    def write(comm, acres, yields):
        us = result.setdefault(comm, {}).setdefault("United States", {})
        for year, ac, yl in (("2024", acres[0], yields[0]), ("2025", acres[1], yields[1])):
            us.setdefault(year, {})["ah_ac"] = int(round(ac * 1000))
            us[year]["yl_bu"] = yl
        us.setdefault("2026", {})["ah_ac"] = int(round(acres[3] * 1000))
        us["2026"]["yl_bu"] = yields[3]
        slot = prior.setdefault(comm, {}).setdefault("United States", {}).setdefault("2026", {})
        slot["ah_ac"] = int(round(acres[2] * 1000))
        slot["yl_bu"] = yields[2]

    if wheat:
        g = [float(x) for x in wheat.groups()]
        write("Wheat", g[:4], g[4:])
    if corn:
        g = [float(x) for x in corn.groups()]
        write("Corn", g[:4], g[4:])
    if soy:
        g = [float(x) for x in soy.groups()]
        write("Soybeans", g[:4], g[4:])


# WASDE prints million units to two decimals, so 0.05 of a million (50 thousand) is
# the edge of rounding. A wider gap is a real difference.
WASDE_ROUND = 50


def apply_to_psd(result: dict, parsed: dict) -> dict:
    """Cross-check World against WASDE and write the U.S. rows. Returns the prior block.

    World history stays the PSD row. For the current marketing year, a WASDE figure
    that disagrees by more than rounding replaces the PSD figure. Fields WASDE does
    not print are left as PSD published them.
    """
    prior = {}
    warnings = []

    def put(comm, country, year, fields, vintage):
        clean = {k: v for k, v in fields.items() if k in ("bs", "pr", "im", "ts", "dc", "ex", "es", "loss") and v is not None}
        if vintage == "sep":
            prior.setdefault(comm, {}).setdefault(country, {})[year] = clean
            return
        slot = result.setdefault(comm, {}).setdefault(country, {}).setdefault(year, {})
        slot.update(clean)

    def check_world(comm, year, fields, take):
        """Compare one WASDE world column with the PSD world row."""
        rec = result.setdefault(comm, {}).setdefault("World", {}).setdefault(year, {})
        for key, wasde in fields.items():
            # Totals are recomputed (world supply is beginning stocks + production).
            # Do not overwrite the stored total-supply field with the WASDE total.
            if key not in ("bs", "pr", "im", "dc", "ex", "es", "loss") or wasde is None:
                continue
            psd = rec.get(key)
            if psd is None:
                if take:
                    rec[key] = wasde
                continue
            if abs(psd - wasde) <= WASDE_ROUND:
                continue
            note = f"  {comm} {year} {key}: PSD {psd:,} vs WASDE {wasde:,}"
            if take:
                rec[key] = wasde
                warnings.append(note + " — uses WASDE")
            else:
                warnings.append(note)

    def wheat_balance(block):
        # The summary use column is the printed domestic total, not total disappearance.
        return {k: block[k] for k in ("pr", "ts", "ex", "dc", "es") if k in block}

    ww = parsed["wheat_world"]
    for year in ("2024", "2025"):
        check_world("Wheat", year, wheat_balance(ww[year]), True)
    check_world("Wheat", "2026", wheat_balance(ww["current"]), True)
    put("Wheat", "World", "2026", wheat_balance(ww["prior"]), "sep")
    wu = parsed["wheat_us"]
    for year in ("2024", "2025"):
        put("Wheat", "United States", year, wu[year], "oct")
    put("Wheat", "United States", "2026", wu["oct"], "oct")
    put("Wheat", "United States", "2026", wu["sep"], "sep")

    corn = parsed["corn"]
    for year in ("2024", "2025"):
        check_world("Corn", year, corn[year], True)
    check_world("Corn", "2026", corn["oct"], True)
    put("Corn", "World", "2026", corn["sep"], "sep")
    put("Corn", "United States", "2026", corn["us_oct"], "oct")
    put("Corn", "United States", "2026", corn["us_sep"], "sep")

    soy = parsed["soy"]
    for year in ("2024", "2025"):
        check_world("Soybeans", year, soy[year], True)
    check_world("Soybeans", "2026", soy["oct"], True)
    put("Soybeans", "World", "2026", soy["sep"], "sep")
    put("Soybeans", "United States", "2026", soy["us_oct"], "oct")
    put("Soybeans", "United States", "2026", soy["us_sep"], "sep")

    oil = parsed["soyoil"]
    check_world("Soybean Oil", "2026", oil["oct"], True)
    put("Soybean Oil", "World", "2026", oil["sep"], "sep")
    put("Soybean Oil", "United States", "2026", oil["us_oct"], "oct")
    put("Soybean Oil", "United States", "2026", oil["us_sep"], "sep")

    if parsed.get("soymeal"):
        meal = parsed["soymeal"]
        check_world("Soybean Meal", "2026", meal["oct"], True)
        put("Soybean Meal", "World", "2026", meal["sep"], "sep")

    cot = parsed["cotton"]
    for year in ("2024", "2025"):
        check_world("Cotton", year, cot["world"][year], True)
        put("Cotton", "United States", year, cot["us"][year], "oct")
    check_world("Cotton", "2026", cot["world"]["oct"], True)
    put("Cotton", "World", "2026", cot["world"]["sep"], "sep")
    put("Cotton", "United States", "2026", cot["us"]["oct"], "oct")
    put("Cotton", "United States", "2026", cot["us"]["sep"], "sep")

    sugar = parsed.get("sugar_us")
    if sugar:
        book = result.setdefault("Sugar", {}).setdefault("United States", {})
        # A prior marketing year moves only when the stored row is already that
        # WASDE line. A different domestic-use line is left as published.
        for year in ("2024", "2025"):
            if _sugar_matches(book.get(year) or {}, sugar.get(year) or {}):
                put("Sugar", "United States", year, sugar[year], "oct")
        put("Sugar", "United States", "2026", sugar["oct"], "oct")
        put("Sugar", "United States", "2026", sugar["sep"], "sep")

    _apply_regions(result, prior, parsed.get("regions") or {}, warnings)

    if warnings:
        print("WASDE / PSD differences:")
        for line in warnings:
            print(line)
    return prior


def _apply_regions(result, prior, regions, warnings):
    """Write every WASDE-printed country cell that is not the PSD figure."""
    keys = ("bs", "pr", "im", "dc", "ex", "es", "loss")
    for comm, places in regions.items():
        book = result.get(comm)
        if not isinstance(book, dict):
            continue
        known = {name.lower(): name for name in book}
        for raw_name, years in places.items():
            country = known.get(raw_name.lower())
            if not country:
                continue
            for year, fields in years.items():
                if year == "prior":
                    slot = prior.setdefault(comm, {}).setdefault(country, {}).setdefault("2026", {})
                    label = f"{comm} {country} 2026 prior"
                else:
                    slot = book[country].setdefault(year, {})
                    label = f"{comm} {country} {year}"
                for key in keys:
                    wasde = fields.get(key)
                    if wasde is None:
                        continue
                    psd = slot.get(key)
                    # Loss is a small residual. Keep the WASDE figure whenever the
                    # report prints it, so the cotton sheet still adds up.
                    rounding = 0 if key == "loss" else WASDE_ROUND
                    if psd is not None and abs(psd - wasde) <= rounding:
                        continue
                    if psd is not None and psd != wasde:
                        warnings.append(f"  {label} {key}: PSD {psd:,} vs WASDE {wasde:,}")
                    slot[key] = wasde


# U.S. Wheat by Class, from the WASDE XML (matrix2 on the wheat supply page).
# A cell the file does not print is omitted. Callers must not fill it.
WHEAT_CLASS_ORDER = (
    "Hard Red Winter",
    "Hard Red Spring",
    "Soft Red Winter",
    "White",
    "Durum",
    "Total",
)
_WHEAT_CLASS_ROWS = {
    "Beginning Stocks": "bs",
    "Production": "pr",
    "Imports": "im",
    "Supply, Total": "ts",
    "Food": "food",
    "Seed": "seed",
    "Feed and Residual": "feed",
    "Domestic Use": "dc",
    "Exports": "ex",
    "Use, Total": "use",
    "Ending Stocks, Total": "es",
    "Ending Stocks": "es",
}
_MONTHS = {
    "Jan": "January", "Feb": "February", "Mar": "March", "Apr": "April",
    "May": "May", "Jun": "June", "Jul": "July", "Aug": "August",
    "Sep": "September", "Oct": "October", "Nov": "November", "Dec": "December",
}


def _norm_label(value: str) -> str:
    text = re.sub(r"[\r\n]+", " ", value or "")
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"\s+\d+/$", "", text)


def _printed_number(raw):
    if raw is None:
        return None
    text = str(raw).strip().replace(",", "")
    if not text:
        return None
    val = float(text)
    return int(val) if val.is_integer() else val


def _year_bits(label: str):
    m = re.search(r"(\d{4})/(\d{2})", label)
    if not m:
        raise ValueError(f"WASDE wheat-by-class year was not read: {label!r}")
    return m.group(1), f"{m.group(1)}/{m.group(2)}", "Proj" in label


def parse_wheat_by_class(xml_bytes: bytes, source_url: str) -> dict:
    """U.S. Wheat by Class from the official WASDE XML. No filled-in cells."""
    import xml.etree.ElementTree as ET

    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as e:
        raise ValueError(f"WASDE XML did not parse: {e}") from e
    report = None
    for rep in root.iter("Report"):
        if "Wheat by Class" in (rep.attrib.get("sub_report_title2") or ""):
            report = rep
            break
    if report is None:
        raise ValueError('WASDE XML has no "U.S. Wheat by Class: Supply and Use" table')
    matrix = report.find("matrix2")
    if matrix is None:
        raise ValueError("WASDE wheat-by-class matrix is missing")
    report_month = (report.attrib.get("Report_Month") or "").strip()
    month_abbr = report_month.split()[0][:3] if report_month else ""
    number = re.search(r"WASDE - (\d+)", report.attrib.get("page_title") or "")

    obs = []
    year_order = []
    for yg in matrix.findall("m2_year_group_Collection/m2_year_group"):
        year = _norm_label(yg.attrib.get("market_year2"))
        if year not in year_order:
            year_order.append(year)
        for mg in yg.findall("m2_month_group_Collection/m2_month_group"):
            attr = _WHEAT_CLASS_ROWS.get(_norm_label(mg.attrib.get("attribute2")))
            if not attr:
                continue
            groups = mg.findall("m2_attribute_group_Collection/m2_attribute_group")
            for ag in groups:
                month = (ag.attrib.get("forecast_month2") or "").strip()
                for order in ag.findall("m2_attribute_order_Collection/m2_attribute_order"):
                    cls = _norm_label(order.attrib.get("attribute_group2"))
                    cell = order.find(".//Cell")
                    raw = cell.attrib.get("cell_value2") if cell is not None else None
                    obs.append((year, month, attr, cls, _printed_number(raw)))

    if not obs:
        raise ValueError("WASDE wheat-by-class table had no figures")
    classes_seen = {row[3] for row in obs}
    missing = [name for name in WHEAT_CLASS_ORDER if name not in classes_seen]
    if missing:
        raise ValueError("WASDE wheat-by-class table is missing " + ", ".join(missing))

    def bucket(year, month, attr):
        out = {}
        for y, m, a, cls, val in obs:
            if y == year and m == month and a == attr and val is not None and cls in WHEAT_CLASS_ORDER:
                out[cls] = val
        return out

    columns = []
    series = {name: {} for name in WHEAT_CLASS_ORDER}
    prior_month = None
    for year in year_order:
        year_id, year_label, proj = _year_bits(year)
        attrs = []
        for _y, _m, attr, _c, _v in obs:
            if _y == year and attr not in attrs:
                attrs.append(attr)
        current_id = year_id
        if not proj:
            columns.append({
                "id": year_id,
                "label": year_label,
                "role": "year",
                "title": f"{year_label} estimate",
            })
            for attr in attrs:
                values = bucket(year, "", attr) or bucket(year, month_abbr, attr)
                for cls, val in values.items():
                    series[cls].setdefault(year_id, {})[attr] = val
            continue
        columns.append({
            "id": current_id,
            "label": year_label,
            "role": "current",
            "title": f"{year_label} projection" + (f", {report_month}" if report_month else ""),
        })
        prior_values = {name: {} for name in WHEAT_CLASS_ORDER}
        for attr in attrs:
            months = []
            for _y, m, a, _c, _v in obs:
                if _y == year and a == attr and m not in months:
                    months.append(m)
            named = [m for m in months if m]
            if month_abbr and month_abbr in named:
                current_month = month_abbr
                others = [m for m in named if m != month_abbr]
            elif "" in months and not named:
                current_month = ""
                others = []
            elif len(named) == 1:
                current_month = named[0]
                others = []
            else:
                raise ValueError(f"WASDE wheat-by-class {year} {attr} months were {months}")
            if len(others) > 1:
                raise ValueError(f"WASDE wheat-by-class {year} {attr} has more than one prior month: {others}")
            for cls, val in bucket(year, current_month, attr).items():
                series[cls].setdefault(current_id, {})[attr] = val
            if others:
                if prior_month and prior_month != others[0]:
                    raise ValueError(f"WASDE wheat-by-class prior month changed from {prior_month} to {others[0]}")
                prior_month = others[0]
                for cls, val in bucket(year, others[0], attr).items():
                    prior_values[cls][attr] = val
        if prior_month:
            for cls, fields in prior_values.items():
                if fields:
                    series[cls]["prior"] = fields

    if prior_month:
        full = _MONTHS.get(prior_month, prior_month)
        current = next(c for c in columns if c["role"] == "current")
        columns.append({
            "id": "prior",
            "label": "Prior",
            "role": "prior",
            "title": f"{full} projection of {current['label']}, where WASDE prints it",
        })

    for name in WHEAT_CLASS_ORDER:
        got = series[name]
        if not any(got.get(c["id"]) for c in columns if c["role"] != "prior"):
            raise ValueError(f"WASDE wheat-by-class row {name} had no figures")

    return {
        "source_url": source_url,
        "wasde_number": number.group(1) if number else None,
        "report_month": report_month or None,
        "title": "U.S. Wheat by Class: Supply and Use",
        "unit": "million bushels",
        "prior_month": prior_month,
        "columns": columns,
        "classes": list(WHEAT_CLASS_ORDER),
        "series": series,
    }
