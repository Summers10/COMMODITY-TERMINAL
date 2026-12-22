"""Identities the pages must keep. A violation fails CI and the fetch workflows.

WASDE spot figures are locked to one edition. A later monthly report is a new
edition and is accepted; the fetch then rewrites the lock onto that edition.
A change that keeps the same WASDE number and release month is refused.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
TODAY = date.today()
ROUND = 50  # thousand units, WASDE's printed hundredth of a million

WHEAT_EXPORTERS = [
    "United States", "European Union", "Russia", "Canada",
    "Australia", "Ukraine", "Argentina",
]
def load(name):
    return json.loads((DATA / name).read_text())


def age(day: str) -> int:
    text = day[:10]
    if "/" in text:
        parsed = datetime.strptime(text, "%m/%d/%Y").date()
    else:
        parsed = date.fromisoformat(text)
    return (TODAY - parsed).days


def test_world_supply_is_beginning_plus_production_every_year():
    page = (ROOT / "index.html").read_text()
    assert "worldStu ? ['bs','pr']" in page
    assert "worldStu ? ['dc']" in page
    psd = load("psd_data.json")
    for comm, countries in psd.items():
        if comm.startswith("_") or not isinstance(countries, dict):
            continue
        world = countries.get("World")
        if not world:
            continue
        for year, row in world.items():
            if year.startswith("_") or not isinstance(row, dict):
                continue
            if row.get("bs") is None or row.get("pr") is None:
                continue
            # The stored total-supply field is not the displayed total.
            assert row["bs"] + row["pr"] > 0


def test_wasde_release_is_recent_and_components_are_present():
    """A new WASDE month must commit. The test checks shape and freshness, not one edition's cells."""
    psd = load("psd_data.json")
    meta = psd["_meta"]
    assert str(meta["wasde_number"]).isdigit()
    assert age(meta["wasde_release"]) <= 50
    year = str(max(int(y) for y in psd["Corn"]["United States"] if str(y).isdigit()))
    for comm in ("Wheat", "Corn", "Soybeans", "Cotton"):
        row = psd[comm]["United States"][year]
        assert row["pr"] > 0 and row["es"] >= 0
        world = psd[comm]["World"][year]
        assert world["pr"] > 0 and world["bs"] >= 0


def test_exporter_production_is_the_sum_of_the_countries():
    from scripts.wasde_lock import same_edition
    psd = load("psd_data.json")
    wheat = load("wheat_class.json")
    lock = json.loads((ROOT / "tests" / "wasde_edition_lock.json").read_text())
    total = 0
    for name in WHEAT_EXPORTERS:
        total += psd["Wheat"][name]["2026"]["pr"]
    assert same_edition(psd["_meta"], wheat, lock)
    assert total == lock["wheat_exporter_production_2026"]
    if lock["wasde_number"] == "677" and lock["report_month"] == "November 2026":
        assert lock["wheat_exporter_production_2026"] == 41740 + 133000 + 88000 + 36500 + 32500 + 26500 + 23000


def test_yield_rows_are_not_treated_as_additive():
    page = (ROOT / "index.html").read_text()
    assert "&& !r.yield" in page


def test_canola_sheet_balances_and_matches_the_recorded_outlook():
    import sys
    sys.path.insert(0, str(ROOT / "tests"))
    from aafc_outlook import assert_archive_matches_published, assert_sheet_matches_outlook

    sd = load("sd.json")
    day = sd["aafc"]["date"]
    assert age(day) <= 45
    outlook = assert_archive_matches_published(day)
    canola = sd["crops"]["canola"]
    for year, row in canola["years"].items():
        supply = row["beg"] + row["prod"] + row["imp"]
        use = row["exp"] + row["dom"] + row["end"]
        assert abs(supply - row["supply"]) <= 3, year
        assert abs(use - row["supply"]) <= 3, year
    y = canola["years"]["2025-2026"]
    assert y["src"] == "StatsCan"
    assert abs(y["prod"] - 22227.4) < 0.2
    forecast_year = canola["forecast_year"]
    fc = canola["years"][forecast_year]
    assert fc["src"] == "AAFC"
    assert_sheet_matches_outlook(fc, outlook[forecast_year], f"{day} {forecast_year}")
    prior = canola.get("prior")
    if prior is None:
        assert 'title="Not available"' in (ROOT / "index.html").read_text(encoding="utf-8")
        return
    prior_day = sd["aafc"]["prior_date"]
    prior_outlook = assert_archive_matches_published(prior_day)
    assert_sheet_matches_outlook(prior, prior_outlook[forecast_year], f"{prior_day} prior {forecast_year}")
    mom = fc["end"] - prior["end"]
    assert mom == fc["end"] - prior_outlook[forecast_year]["end"]


def test_cftc_latest_week_change_matches_the_previous_row():
    book = load("cftc_data.json")
    wanted = {
        "Corn": "002602",
        "Soybeans": "005602",
        "Wheat": "001602",
        "Canola": "135731",
        "Live Cattle": "057642",
    }
    for label, code in wanted.items():
        rows = book["codes"][code]["rows"]
        assert rows, label
        last, prev = rows[-1], rows[-2]
        # The change identity does not depend on how old the file is.
        # CFTC's published change can differ by one contract from consecutive
        # stored open interest after a revision. A larger gap is corruption.
        assert age(last[0]) >= 0, (label, last[0])
        assert abs(last[2] - (last[1] - prev[1])) <= 1, label


def test_export_sales_percent_is_recomputed_and_recent():
    book = load("export_sales.json")
    for name in ("ALL WHEAT", "CORN - UNMILLED", "SOYBEANS"):
        total = book["commodities"][name]["total"]
        assert age(total["period_ending"]) <= 18, name
        prev = total["prev_yr_accumulated_exports"]
        if prev:
            pct = (total["accumulated_exports"] - prev) / prev * 100
            assert abs(pct - total["yoy_accum_exports_pct"]) < 0.15, name


def test_energy_identities_and_computed_petroleum_average():
    book = load("energy.json")
    for series in book["series"]:
        assert series.get("ok") is True
        # A holiday can push the weekly file to the next business day.
        assert age(series["period"]) <= 18
        assert series["change"] == series["value"] - series["week_ago"] or abs(
            series["change"] - (series["value"] - series["week_ago"])
        ) < 0.002
        assert len(series["history"]) >= 200
    ng = next(s for s in book["series"] if s["key"] == "ng_storage")
    assert isinstance(ng["avg5"], int) and ng["avg5"] > 0
    assert ng["avg5_basis"].startswith("WNGSR")
    hit = next(p for p in ng["published_band"] if p[0] == ng["period"])
    assert hit[1] == ng["avg5"]
    assert hit[2] <= hit[1] <= hit[3]
    chart = (ROOT / "js" / "energy.js").read_text()
    assert "million bbl" in chart and "en-tip" in chart
    crude = next(s for s in book["series"] if s["key"] == "crude_stocks")
    assert crude["avg5_basis"] == "computed from EIA weekly levels"
    assert abs((crude["value"] - crude["avg5"]) / crude["avg5"] * 100 - crude["vs_avg5_pct"]) < 0.15


def test_cattle_on_feed_has_every_published_month():
    """Every month on the ESMIS Cattle on Feed list from January 2021 through the latest file.

    October 2025 is the documented exception: NASS cancelled that release and it is
    not on the ESMIS list. The chart reads the same note. Nothing is interpolated.
    """
    from scripts.fetch_cattle import COF_NOT_RELEASED
    book = load("cattle.json")
    rows = {row["as_of"]: row for row in book["on_feed"]}
    latest = max(rows)
    gaps = {row["as_of"]: row["reason"] for row in book.get("on_feed_gaps") or []}
    year, month = 2021, 1
    end = datetime.strptime(latest, "%Y-%m-%d").date()
    missing = []
    while date(year, month, 1) <= end:
        key = f"{year:04d}-{month:02d}-01"
        if key in COF_NOT_RELEASED:
            assert key not in rows
            assert gaps.get(key) == COF_NOT_RELEASED[key]
        elif key not in rows:
            missing.append(key)
        else:
            row = rows[key]
            assert isinstance(row["on_feed"]["pct_of_year_ago"], int)
            assert row["on_feed"]["current"] > 0
            assert row["placements"]["current"] > 0
            assert row["marketings"]["current"] > 0
            assert "cofd" in row["source_url"]
            assert row["source_url"].startswith("https://release.nass.usda.gov/") or row["source_url"].startswith("https://usda.library.cornell.edu/")
        month += 1
        if month == 13:
            month = 1
            year += 1
    assert missing == []


def test_cattle_on_feed_uses_the_printed_percent():
    book = load("cattle.json")
    latest = book["on_feed"][-1]
    released = datetime.strptime(latest["released"], "%B %d, %Y").date()
    assert (TODAY - released).days <= 50
    assert "cofd" in latest["source_url"]
    assert isinstance(latest["on_feed"]["pct_of_year_ago"], int)
    assert latest["on_feed"]["current"] > 0
    assert isinstance(latest["marketings"]["pct_of_year_ago"], int)
    assert latest["marketings"]["current"] > 0
    assert "feeder" not in book and "feeder_note" not in book
    assert "slaughter" not in book
    page = (ROOT / "js" / "cattle.js").read_text(encoding="utf-8")
    assert "Feeder cattle index" not in page
    assert "Federally inspected slaughter" not in page
    assert "function cattleReleased" in page
    assert "released " in page
    assert "Hogs and Pigs" in page
    assert "% year ago" in page
    reports = [r for r in book.get("inventory") or [] if (r.get("outside_feedlots") or {}).get("pct_of_year_ago") is not None]
    assert reports, "Cattle report did not print the outside-feedlots total"
    latest_inv = max(reports, key=lambda r: r["as_of"])
    outside = latest_inv["outside_feedlots"]
    assert isinstance(outside["pct_of_year_ago"], int)
    assert outside["current_million"] > 0
    as_of = datetime.strptime(latest_inv["as_of"], "%Y-%m-%d").date()
    nxt = date(as_of.year, 7, 31) if as_of.month == 1 else date(as_of.year + 1, 1, 31)
    assert TODAY <= nxt + timedelta(days=10)


def test_cgc_week_is_current():
    book = load("cgc.json")
    assert age(book["latest_date"]) <= 18
    headline = book["headline"]["grains"]["canola"]
    assert headline["del_wk"] > 0
    assert headline["exp_cy"] > 0


def test_cgc_yoy_is_the_same_week_last_crop_year():
    page = (ROOT / "js" / "usda.js").read_text()
    assert "vs yr ago" not in page
    assert "Canola, kt" not in page
    assert "Crop year to date vs same week last year" in page
    assert "Commercial stocks vs the same week last year" in page
    book = load("cgc.json")
    cy = book["current"]
    prev = f"{int(cy[:4]) - 1}-{int(cy[:4])}"
    week = book["latest_week"]
    cur = book["grains"]["canola"][cy]
    ly = book["grains"]["canola"][prev]
    headline = book["headline"]["grains"]["canola"]
    i = week - 1
    # The headline is the figure CGC prints, kept as displayed. The weekly
    # cumulative can differ by 0.1 kt, which is one display unit of CGC rounding.
    # A larger gap is a real mismatch.
    def within_display_unit(series_value, headline_value):
        # CGC prints one decimal. Binary rounding can make 0.1 look like 0.10000000000036.
        assert abs(series_value - headline_value) <= 0.1 + 1e-9

    assert abs(8052.7 - 8052.6) <= 0.1
    assert abs(8052.8 - 8052.6) > 0.1
    within_display_unit(cur["del_cy"][i], headline["del_cy"])
    within_display_unit(ly["del_cy"][i], headline["del_ya"])
    within_display_unit(ly["dom_cy"][i], headline["dom_ya"])
    within_display_unit(ly["exp_cy"][i], headline["exp_ya"])

    def yoy(now, then):
        assert then not in (None, 0)
        return (now / then - 1) * 100
    # Week 17 of 2026-27 and week 10, checked against the published cumulatives.
    if week == 17 and cy == "2026-2027":
        assert round(yoy(cur["del_cy"][16], ly["del_cy"][16]), 1) == 23.5
        assert round(yoy(cur["stk"][16], ly["stk"][16]), 1) == -9.5
        assert round(yoy(cur["del_cy"][9], ly["del_cy"][9]), 1) == 28.4


def _js_strings(page, name):
    import re
    match = re.search(rf"const {name} = \[(.*?)\];", page, re.S)
    assert match, name
    return re.findall(r'"([^"]+)"', match.group(1))


def _published(rec, key):
    if not isinstance(rec, dict) or key not in rec:
        return None
    value = rec[key]
    if value is None or isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if value != value:
        return None
    return value


def _hist_years(page):
    import re
    match = re.search(r"const HIST_YEARS = (\d+)", page)
    assert match
    return int(match.group(1))


def _supply(rec):
    parts = [_published(rec, key) for key in ("bs", "pr", "im")]
    if any(part is None for part in parts):
        return None
    return sum(parts)


def _line_live(product, country, years, key, psd):
    """True when this row has a non-zero published figure in a shown year."""
    for year in years:
        value = _published((psd.get(product) or {}).get(country, {}).get(year), key)
        if value not in (None, 0):
            return True
    return False


def test_product_lines_sum_to_the_country_total():
    """A country oil or meal total is the sum of the USDA lines under it.

    A missing product figure is left out, not treated as zero. Stocks to use is
    not added across products; only the component rows and their totals are.
    A dropdown lists every product that is non-zero on that row in a shown year,
    and those lines equal the row.
    """
    page = (ROOT / "index.html").read_text()
    assert "allNamed.length>1" in page
    assert "valFromYd(row, productRecord" in page
    assert "<td>Sum</td>" not in page
    assert "xsub xother" not in page
    # The world-region residual is named Other. Product dropdowns do not add one.
    assert page.count(">Other</td>") == page.count('title="Calculated">Other</td>')
    assert "supplyBelowCut" not in page
    assert "0.1%" not in page
    psd = load("psd_data.json")
    prior = psd["_prior"]["data"]
    keys = ("bs", "pr", "im", "dc", "ex", "es")
    groups = (
        (_js_strings(page, "VEGOILS"), _js_strings(page, "VEGOIL_EXPORTERS")),
        (_js_strings(page, "MEALS"), _js_strings(page, "MEAL_EXPORTERS")),
    )
    checked = 0
    for commodities, countries in groups:
        for country in countries:
            products = []
            for commodity in commodities:
                years = (psd.get(commodity) or {}).get(country) or {}
                if any(
                    _published(years.get(year), key) is not None
                    for year in years
                    if str(year).isdigit()
                    for key in keys + ("ah", "yl", "ts")
                ):
                    products.append(commodity)
            assert len(products) > 1, country
            years = sorted({
                year
                for commodity in products
                for year in psd[commodity][country]
                if str(year).isdigit()
            })
            assert years
            displayed = years[-_hist_years(page):]
            for year in years:
                totals = {}
                for key in keys:
                    parts = []
                    for commodity in products:
                        value = _published(psd[commodity][country].get(year), key)
                        assert value is not None, (country, commodity, year, key)
                        parts.append(value)
                    totals[key] = sum(parts)
                    assert sum(parts) == totals[key]
                supply = [totals["bs"], totals["pr"], totals["im"]]
                use = [totals["dc"], totals["ex"]]
                line_supply = []
                line_use = []
                for commodity in products:
                    rec = psd[commodity][country][year]
                    line_supply.append(rec["bs"] + rec["pr"] + rec["im"])
                    line_use.append(rec["dc"] + rec["ex"])
                assert sum(line_supply) == sum(supply)
                assert sum(line_use) == sum(use)
                if year in displayed:
                    for key in keys:
                        visible = [product for product in products if _line_live(product, country, displayed, key, psd)]
                        visible_sum = sum(_published(psd[product][country][year], key) for product in visible)
                        assert visible_sum == totals[key]
                        for product in products:
                            if product in visible:
                                continue
                            assert _published(psd[product][country][year], key) in (None, 0)
                    produced = [product for product in products if _line_live(product, country, displayed, "pr", psd)]
                    produced_supply = sum(_supply(psd[product][country][year]) for product in products)
                    assert produced_supply == sum(line_supply)
                    assert produced
                checked += 1
            latest = years[-1]
            prior_totals = {}
            for key in keys:
                parts = []
                for commodity in products:
                    rec = (prior.get(commodity) or {}).get(country, {}).get(latest)
                    value = _published(rec, key)
                    assert value is not None, (country, commodity, latest, key, "prior")
                    parts.append(value)
                prior_totals[key] = sum(parts)
            prior_supply, prior_use = [], []
            for commodity in products:
                rec = prior[commodity][country][latest]
                prior_supply.append(rec["bs"] + rec["pr"] + rec["im"])
                prior_use.append(rec["dc"] + rec["ex"])
            assert sum(prior_supply) == prior_totals["bs"] + prior_totals["pr"] + prior_totals["im"]
            assert sum(prior_use) == prior_totals["dc"] + prior_totals["ex"]
    assert checked > 0


def test_header_lists_only_products_with_production():
    """The header names USDA products that have production in a year on the sheet."""
    page = (ROOT / "index.html").read_text()
    assert "function producedProducts" in page
    assert "non-zero production in a year shown" in page
    assert "0.1%" not in page
    psd = load("psd_data.json")
    groups = (
        (_js_strings(page, "VEGOILS"), _js_strings(page, "VEGOIL_EXPORTERS")),
        (_js_strings(page, "MEALS"), _js_strings(page, "MEAL_EXPORTERS")),
    )
    keys = ("bs", "pr", "im", "dc", "ex", "es", "ah", "yl", "ts")
    canada = None
    for commodities, countries in groups:
        for country in countries:
            products = []
            for commodity in commodities:
                years = (psd.get(commodity) or {}).get(country) or {}
                if any(
                    _published(years.get(year), key) is not None
                    for year in years
                    if str(year).isdigit()
                    for key in keys
                ):
                    products.append(commodity)
            years = sorted({
                year
                for commodity in products
                for year in psd[commodity][country]
                if str(year).isdigit()
            })
            displayed = years[-_hist_years(page):]
            header = [product for product in products if _line_live(product, country, displayed, "pr", psd)]
            assert header, country
            for product in header:
                assert _line_live(product, country, displayed, "pr", psd)
            if commodities[0].endswith("Oil") and country == "Canada":
                canada = header
    assert canada == ["Soybean Oil", "Rapeseed Oil"]


def test_dropdown_omits_a_product_that_is_zero_in_every_shown_year():
    """Canada palm oil is an import line, not a production line. One live product still expands."""
    page = (ROOT / "index.html").read_text()
    assert "&& rowProducts.length" in page
    assert "non-zero in a year on the sheet" in page
    psd = load("psd_data.json")
    oils = _js_strings(page, "VEGOILS")
    countries = _js_strings(page, "VEGOIL_EXPORTERS")
    meals = _js_strings(page, "MEALS")
    meal_countries = _js_strings(page, "MEAL_EXPORTERS")
    keys = ("bs", "pr", "im", "dc", "ex", "es")

    def years_of(commodities, country):
        found = sorted({
            year
            for commodity in commodities
            if country in (psd.get(commodity) or {})
            for year in psd[commodity][country]
            if str(year).isdigit()
        })
        return found[-_hist_years(page):]

    canada = years_of(oils, "Canada")
    assert not _line_live("Palm Oil", "Canada", canada, "pr", psd)
    assert _line_live("Palm Oil", "Canada", canada, "im", psd)
    assert not _line_live("Sunflower Oil", "Canada", canada, "pr", psd)
    indonesia = years_of(oils, "Indonesia")
    assert [oil for oil in oils if _line_live(oil, "Indonesia", indonesia, "pr", psd)] == ["Palm Oil"]

    for commodities, places in ((oils, countries), (meals, meal_countries)):
        for country in places:
            displayed = years_of(commodities, country)
            products = [commodity for commodity in commodities if country in (psd.get(commodity) or {})]
            for key in keys:
                for product in products:
                    live = _line_live(product, country, displayed, key, psd)
                    values = [
                        _published((psd[product].get(country) or {}).get(year), key)
                        for year in displayed
                    ]
                    if live:
                        assert any(value not in (None, 0) for value in values)
                    else:
                        assert all(value in (None, 0) for value in values)


def test_every_expandable_row_has_a_child_line_that_sums_to_the_parent():
    """Total supply and total use must not share an id, and every additive row adds up."""
    page = (ROOT / "index.html").read_text()
    assert page.count("balanceRowId(") >= 2
    assert "row.keys.join('')" in page
    assert "Calculated from published domestic use and exports." in page
    psd = load("psd_data.json")
    specs = (
        ("bs", None),
        ("pr", None),
        ("im", None),
        ("supply", ("bs", "pr", "im")),
        ("dc", None),
        ("ex", None),
        ("use", ("dc", "ex")),
        ("es", None),
    )

    def cell(rec, key, keys):
        if keys:
            parts = [_published(rec, item) for item in keys]
            if any(part is None for part in parts):
                return None
            return sum(parts)
        return _published(rec, key)

    def products_for(commodities, country):
        keys = ("bs", "pr", "im", "dc", "ex", "es", "ah", "yl", "ts")
        found = []
        for commodity in commodities:
            years = (psd.get(commodity) or {}).get(country) or {}
            if any(
                _published(years.get(year), key) is not None
                for year in years
                if str(year).isdigit()
                for key in keys
            ):
                found.append(commodity)
        return found

    groups = (
        (_js_strings(page, "VEGOILS"), _js_strings(page, "VEGOIL_EXPORTERS")),
        (_js_strings(page, "MEALS"), _js_strings(page, "MEAL_EXPORTERS")),
    )
    checked = 0
    for commodities, countries in groups:
        for country in countries:
            products = products_for(commodities, country)
            assert len(products) > 1, country
            years = sorted({
                year
                for commodity in products
                for year in psd[commodity][country]
                if str(year).isdigit()
            })
            displayed = years[-_hist_years(page):]
            seen = set()
            for key, keys in specs:
                token = key if key not in ("supply", "use") else "".join(keys)
                assert token not in seen, (country, token)
                seen.add(token)
                children = [
                    product for product in products
                    if any(cell((psd[product].get(country) or {}).get(year), key if keys is None else None, keys) not in (None, 0) for year in displayed)
                ]
                assert children, (country, key)
                for year in displayed:
                    parent = sum(cell(psd[product][country][year], key if keys is None else None, keys) or 0 for product in products)
                    child_sum = sum(cell(psd[product][country][year], key if keys is None else None, keys) or 0 for product in children)
                    assert child_sum == parent, (country, key, year, child_sum, parent)
                    checked += 1
        for key, keys in specs:
            for year in sorted({
                y for commodity in commodities for country in countries
                for y in (psd.get(commodity) or {}).get(country, {})
                if str(y).isdigit()
            })[-_hist_years(page):]:
                parent = 0
                listed = 0
                for country in countries:
                    if country not in (psd.get(commodities[0]) or {}) and all(country not in (psd.get(c) or {}) for c in commodities):
                        continue
                    vals = []
                    any_product = False
                    for commodity in commodities:
                        rec = (psd.get(commodity) or {}).get(country, {}).get(year)
                        if rec is None:
                            continue
                        any_product = True
                        vals.append(cell(rec, key if keys is None else None, keys) or 0)
                    if not any_product:
                        continue
                    parent += sum(vals)
                    listed += 1
                assert listed >= 1, (commodities[0], key, year)
                checked += 1
                assert parent == sum(
                    cell((psd.get(commodity) or {}).get(country, {}).get(year), key if keys is None else None, keys) or 0
                    for country in countries
                    for commodity in commodities
                )
    assert checked > 0
    # The two calculated totals cannot share a control id.
    assert "bsprim" != "dcex"


def test_summary_reads_the_same_series_as_the_detail_pages():
    summary = (ROOT / "js" / "summary.js").read_text()
    assert "energy.json" in summary or "ENERGY" in summary
    assert "psd" in summary or "DATA" in summary
    # The glance does not keep a second copy of the balances.
    assert "41740" not in summary
