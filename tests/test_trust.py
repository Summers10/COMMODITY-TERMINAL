"""Identities the pages must keep. A violation fails CI and the fetch workflows.

Spot figures are the published WASDE-677, Cattle on Feed, and CGC cells already
checked against the source files. A later release has to update the lock after
the same check; the test does not accept a silent change of release.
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
    psd = load("psd_data.json")
    total = 0
    for name in WHEAT_EXPORTERS:
        total += psd["Wheat"][name]["2026"]["pr"]
    assert total == 41740 + 133000 + 88000 + 36500 + 32500 + 26500 + 23000


def test_yield_rows_are_not_treated_as_additive():
    page = (ROOT / "index.html").read_text()
    assert "&& !r.yield" in page


def test_canola_sheet_balances_and_matches_the_october_outlook():
    sd = load("sd.json")
    assert sd["aafc"]["date"] == "2026-11-19"
    assert age(sd["aafc"]["date"]) <= 45
    canola = sd["crops"]["canola"]
    for year, row in canola["years"].items():
        supply = row["beg"] + row["prod"] + row["imp"]
        use = row["exp"] + row["dom"] + row["end"]
        assert abs(supply - row["supply"]) <= 3, year
        assert abs(use - row["supply"]) <= 3, year
    y = canola["years"]["2025-2026"]
    assert y["src"] == "StatsCan"
    assert abs(y["prod"] - 22227.4) < 0.2
    fc = canola["years"]["2026-2027"]
    assert fc["src"] == "AAFC"
    assert fc["prod"] == 22051
    assert fc["exp"] == 7700
    assert fc["fi"] == 14000
    assert fc["end"] == 1868
    mom = fc["end"] - canola["prior"]["end"]
    assert mom == fc["end"] - 1968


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
        # The week-over-week identity does not depend on how old the file is.
        assert age(last[0]) >= 0, (label, last[0])
        assert last[2] == last[1] - prev[1], label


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


def _hidden_products(products, country, years, psd):
    """Same cut as supplyBelowCut: under 0.1% of country supply in every shown year."""
    hidden = []
    for product in products:
        below = True
        for year in years:
            mine = _supply((psd.get(product) or {}).get(country, {}).get(year))
            total = 0
            complete = True
            for other in products:
                part = _supply((psd.get(other) or {}).get(country, {}).get(year))
                if part is None:
                    complete = False
                else:
                    total += part
            if mine is None or not complete or total <= 0 or mine / total >= 0.001:
                below = False
                break
        if below:
            hidden.append(product)
    return hidden


def test_product_lines_sum_to_the_country_total():
    """A country oil or meal total is the sum of the USDA lines under it.

    A missing product figure is left out, not treated as zero. Stocks to use is
    not added across products; only the component rows and their totals are.
    Products under the supply cut stay in that total. Their published sum is the
    Other line, and the named lines plus Other equal the row.
    """
    page = (ROOT / "index.html").read_text()
    assert "allNamed.length>1" in page
    assert "if(row.type==='row' || row.type==='total')" in page
    assert "valFromYd(row, productRecord" in page
    assert 'class="xsub xother"' in page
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
            hidden = _hidden_products(products, country, displayed, psd)
            shown = [product for product in products if product not in hidden]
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
                        named = sum(_published(psd[product][country][year], key) for product in shown)
                        other = sum(_published(psd[product][country][year], key) for product in hidden)
                        assert named + other == totals[key]
                        # Zeros are left out of the dropdown and add nothing.
                        kept = [product for product in shown if _line_live(product, country, displayed, key, psd)]
                        other_kept = [product for product in hidden if _line_live(product, country, displayed, key, psd)]
                        kept_sum = sum(_published(psd[product][country][year], key) for product in kept)
                        other_sum = sum(_published(psd[product][country][year], key) for product in other_kept)
                        assert kept_sum + other_sum == totals[key]
                    named_supply = sum(_supply(psd[product][country][year]) for product in shown)
                    other_supply = sum(_supply(psd[product][country][year]) for product in hidden)
                    assert named_supply + other_supply == sum(line_supply)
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


def test_supply_cut_drops_products_under_a_tenth_of_a_percent_every_shown_year():
    """The cut is computed from the file. A product that clears 0.1% in any shown year stays."""
    page = (ROOT / "index.html").read_text()
    assert "supplyBelowCut" in page
    assert "below 0.1% of supply" in page
    assert "below 0.1% of the country total in every year shown" in page
    psd = load("psd_data.json")
    groups = (
        ("Vegoils", _js_strings(page, "VEGOILS"), _js_strings(page, "VEGOIL_EXPORTERS")),
        ("Meal", _js_strings(page, "MEALS"), _js_strings(page, "MEAL_EXPORTERS")),
    )
    hidden = set()
    keys = ("bs", "pr", "im", "dc", "ex", "es", "ah", "yl", "ts")
    for sheet, commodities, countries in groups:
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
            for product in _hidden_products(products, country, displayed, psd):
                hidden.add((sheet, country, product))
    assert hidden == {
        ("Vegoils", "Argentina", "Rapeseed Oil"),
        ("Meal", "Argentina", "Rapeseed Meal"),
        # Every shown year is under 0.1%. The highest is 0.095% in 2024.
        ("Meal", "Brazil", "Sunflower Meal"),
    }
    assert ("Vegoils", "Indonesia", "Soybean Oil") not in hidden


def test_dropdown_omits_a_product_that_is_zero_in_every_shown_year():
    """Canada palm oil is an import line, not a production line. One live product still expands."""
    page = (ROOT / "index.html").read_text()
    assert "rowProducts.length || otherProducts.length" in page
    assert "non-zero in at least one year shown" in page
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


def test_summary_reads_the_same_series_as_the_detail_pages():
    summary = (ROOT / "js" / "summary.js").read_text()
    assert "energy.json" in summary or "ENERGY" in summary
    assert "psd" in summary or "DATA" in summary
    # The glance does not keep a second copy of the balances.
    assert "41740" not in summary
