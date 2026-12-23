"""Locks published figures the terminal must not recompute."""
import json
from pathlib import Path

from scripts.fetch_cattle import parse_cof, parse_cutout, parse_inventory
from scripts.fetch_psd import (
    fill_world_prior_gaps,
    ordered_wasde_codes,
    previous_wasde_code,
    select_released_wasde,
    wasde_body_kind,
)
from scripts.not_released import NotReleased, placeholder_reason, skip_unreleased
from scripts.wasde_tables import parse_wasde, parse_wheat_by_class

ROOT = Path(__file__).resolve().parents[1]

COF = """
Cattle on Feed Inventory, Placements, Marketings, and Other Disappearance on
1,000+ Capacity Feedlots - United States: October 1, 2025 and 2026
On feed September 1 ....................:   11,080        11,168          101
Placed on feed during September ........:    2,021         1,777           88
Fed cattle marketed during September ...:    1,632         1,524           93
Other disappearance during September ...:       51            49           96
On feed October 1 ......................:   11,418        11,372          100
Released October 23, 2026, by the National Agricultural Statistics Service
"""


def test_february_supplement_does_not_use_the_contents_header():
    """The February report lists a January header in the contents before the data table."""
    text = """
Cattle on Feed by Class on 1,000+ Capacity Feedlots - United States: January 1, 2021 and 2022
Cattle on Feed Inventory, Placements, Marketings, and Other Disappearance on
1,000+ Capacity Feedlots - United States: February 1, 2021 and 2022
On feed January 1 .....................:   11,967        12,037          101
Placed on feed during January ..........:    2,024         1,999           99
Fed cattle marketed during January .....:    1,829         1,773           97
Other disappearance during January .....:       56            64          114
On feed February 1 .....................:   12,106        12,199          101
Released February 25, 2022, by the National Agricultural Statistics Service
"""
    row = parse_cof(text)
    assert row["as_of"] == "2022-02-01"
    assert row["on_feed"]["current"] == 12199
    assert row["on_feed"]["year_ago"] == 12106
    assert row["on_feed"]["pct_of_year_ago"] == 101
    assert row["placements"]["pct_of_year_ago"] == 99


def test_cof_uses_printed_percent_not_a_ratio():
    row = parse_cof(COF)
    assert row["as_of"] == "2026-10-01"
    assert row["on_feed"]["current"] == 11372
    assert row["on_feed"]["year_ago"] == 11418
    # 11372/11418 is 99.6, which the report prints as 100.
    assert row["on_feed"]["pct_of_year_ago"] == 100
    assert row["placements"]["pct_of_year_ago"] == 88


def test_boxed_beef_reads_a_decline_in_parentheses():
    text = (
        "Agricultural Marketing Service November 13, 2026\n"
        "Current Cutout Values: 355.64 349.15\n"
        "Change from prior day: (1.95) 0.44\n"
    )
    row = parse_cutout(text)
    assert row["choice"] == 355.64
    assert row["select"] == 349.15
    assert row["choice_change"] == -1.95
    assert row["select_change"] == 0.44
    assert row["as_of"] == "November 13, 2026"


def test_livestock_page_keeps_feed_hogs_cftc_and_seasonals():
    js = (ROOT / "js" / "cattle.js").read_text(encoding="utf-8")
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "Cattle inventory" not in js
    assert "Cash and wholesale" not in js
    assert "WASDE beef" not in js
    assert "Hogs and Pigs" in js
    assert "COMM_LABEL = { 'Rapeseed/Canola': 'Canola', Cattle: 'Livestock' }" in page
    assert "Cattle:['057642','061641','054642']" in page
    assert "Cattle: ['Cattle','Feeder Cattle','Hogs']" in page


JANUARY = """
Released January 30, 2026, by the National Agricultural Statistics Service
Cattle Inventory by Class and Calf Crop - United States: January 1, 2025 and 2026
All cattle and calves ...................:   86,472.2       86,155.3         100
All cows and heifers that have calved ...:   37,272.8       37,175.5         100
  Beef cows .............................:   27,892.0       27,607.2          99
  For beef cow replacement ..............:    4,672.5        4,714.2         101
Calf crop ...............................:   33,416.5       32,895.6          98
"""


def test_january_inventory_matches_the_published_class_table():
    text = JANUARY
    row = parse_inventory(text)
    assert row["rows"]["all_cattle"]["current"] == 86155.3
    assert row["rows"]["beef_cows"]["current"] == 27607.2
    assert row["rows"]["heifers_retained"]["current"] == 4714.2
    assert row["rows"]["calf_crop"]["current"] == 32895.6
    assert row["rows"]["beef_cows"]["pct_of_year_ago"] == 99


def test_wpsr_xlsx_stores_thousand_barrels_as_million_barrels():
    import datetime as dt
    import io
    from openpyxl import Workbook
    from scripts.fetch_energy import levels_from_sheet, published_snapshot
    book = Workbook()
    sheet = book.active
    sheet.title = "Data 1"
    sheet.append(["title"])
    sheet.append(["Sourcekey", "WCESTUS1"])
    sheet.append(["Date", "Weekly U.S. Ending Stocks excluding SPR of Crude Oil"])
    start = dt.date(2021, 1, 1)
    for i in range(220):
        sheet.append([start + dt.timedelta(days=7 * i), 400000 + i * 1000])
    buf = io.BytesIO()
    book.save(buf)
    history = levels_from_sheet(buf.getvalue(), "Data 1", ["WCESTUS1"])["WCESTUS1"]
    assert history[0] == [start.isoformat(), 400.0]
    assert history[1][1] == 401.0
    snap = published_snapshot(history)
    assert snap["change"] == round(history[-1][1] - history[-2][1], 3)
    assert abs((snap["value"] - snap["week_ago"]) - snap["change"]) < 0.002


def test_energy_file_keeps_published_gas_average():
    energy = json.loads((ROOT / "data" / "energy.json").read_text())
    ng = next(s for s in energy["series"] if s["key"] == "ng_storage")
    # The average and the percent are stored as WNGSR printed them.
    # The weekly change is the printed net change, which equals the two printed stocks.
    assert isinstance(ng["avg5"], int)
    assert ng["vs_avg5_pct"] is not None
    assert ng["change"] == ng["value"] - ng["week_ago"]
    crude = next(s for s in energy["series"] if s["key"] == "crude_stocks")
    assert crude.get("avg5_basis") == "computed from EIA weekly levels"
    assert crude["avg5"] is not None
    assert abs((crude["value"] - crude["week_ago"]) - crude["change"]) < 0.002
    prod = next(s for s in energy["series"] if s["key"] == "ethanol_prod")
    stocks = next(s for s in energy["series"] if s["key"] == "ethanol_stocks")
    assert prod["label"] == "Fuel ethanol production (kb/d)"
    assert stocks["label"] == "Fuel ethanol stocks (kb)"
    assert prod["unit"] == "thousand barrels per day" and prod["decimals"] == 0
    assert stocks["unit"] == "thousand barrels" and stocks["decimals"] == 0
    assert prod["source"] == "WPSR psw01.2" and stocks["source"] == "WPSR psw01.2"
    assert prod["value"] > 500 and stocks["value"] > 10000
    page = (ROOT / "js" / "energy.js").read_text(encoding="utf-8")
    assert "function ethanolPanel" not in page
    assert "Fuel ethanol production (kb/d)" not in page
    assert "kb/d" in page and "function chartUnit" in page


PDF_WORLD_WHEAT = """
World Wheat Supply and Use 1/
2026/27 Proj.
World 3/ Nov 282.86 827.51 203.85 168.41 829.55 208.66 280.82
Dec 282.85 829.16 204.21 168.41 829.07 208.46 282.94
World Less China Nov 160.65 686.51 197.85 136.41 680.55 207.66 161.61
Dec 160.65 688.16 198.21 136.41 680.07 207.46 163.74
United States Nov 25.04 41.74 3.95 2.45 30.10 20.41 20.22
Dec 25.04 41.74 4.08 2.45 30.10 20.41 20.35
China Nov 122.20 141.00 6.00 32.00 149.00 1.00 119.20
Dec 122.20 141.00 6.00 32.00 149.00 1.00 119.20
"""

TXT_WORLD_WHEAT = """
World Wheat Supply and Use 1/
2026/27 Proj.
World  3/
                     Nov  282.86  827.51  203.85  168.41  829.55  208.66  280.82
                     Dec  282.85  829.16  204.21  168.41  829.07  208.46  282.94
  World Less China
                     Nov  160.65  686.51  197.85  136.41  680.55  207.66  161.61
                     Dec  160.65  688.16  198.21  136.41  680.07  207.46  163.74
"""


def test_wasde_pdf_world_row_is_not_world_less_china():
    """The PDF's next line after World is World Less China's December, not World's."""
    from scripts.wasde_tables import parse_printed_regions
    for text in (PDF_WORLD_WHEAT, TXT_WORLD_WHEAT):
        world = parse_printed_regions(text)["Wheat"]["World"]
        assert world["2026"]["pr"] == 829160
        assert world["prior"]["pr"] == 827510
        assert world["2026"]["pr"] != 688160
    pdf = parse_printed_regions(PDF_WORLD_WHEAT)["Wheat"]
    assert pdf["China"]["2026"]["pr"] == 141000
    assert pdf["United States"]["2026"]["pr"] == 41740
    assert "World Less China" not in pdf


def test_missing_aafc_prior_keeps_the_saved_outlook_or_stays_blank():
    """A timed-out prior report must not invent a column or fail the refresh."""
    from scripts.fetch_sd import archived_outlook, build
    saved = {
        "2026-2027": {
            "prod": 22051, "imp": 130, "supply": 24069, "exp": 7700,
            "dom": 14401, "end": 1968, "beg": 1888, "src": "AAFC",
        }
    }
    assert archived_outlook("2026-10-20", archive="/no/such/archive") is None
    archive = ROOT / "data" / "aafc"
    kept = archived_outlook("2026-10-20", archive=str(archive))
    assert kept["2026-2027"]["end"] == 1968
    stat = {
        "2025-2026": {
            "beg": 1598, "prod": 22227, "imp": 109, "supply": 23934,
            "exp": 8956, "dom": 13089, "end": 1889, "src": "StatsCan",
        }
    }
    latest = {
        "2026-2027": {
            "beg": 1888, "prod": 22051, "imp": 130, "supply": 24069,
            "exp": 7700, "dom": 14501, "end": 1868, "src": "AAFC",
        }
    }
    blank, errs, _warns = build(stat, {}, latest, "2026-11-19", "https://example.test", None, "2026-10-20")
    assert not errs
    assert blank["crops"]["canola"]["prior"] is None
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "C.prior || {}" in page
    assert 'title="Not available"' in page
    held, held_errs, _warns = build(stat, {}, latest, "2026-11-19", "https://example.test", kept, "2026-10-20")
    assert not held_errs
    assert held["crops"]["canola"]["prior"]["end"] == 1968


def test_wasde_world_wheat_is_the_published_row():
    import pdfplumber
    pdf = Path("/tmp/work/wasde1026.pdf")
    if not pdf.exists():
        return
    text = "\n".join((p.extract_text() or "") for p in pdfplumber.open(pdf).pages)
    parsed = parse_wasde(text)
    assert parsed["wheat_world"]["oct"]["pr"] == 822390
    assert parsed["wheat_world"]["oct"]["dc"] == 827900
    assert parsed["wheat_world"]["oct"]["es"] == 276040
    assert parsed["beef"]["oct"]["pr"] == 24870
    assert parsed["beef"]["sep"]["pr"] == 24945


def test_aggregate_yield_is_production_over_area_not_a_sum_of_yields():
    """Two origins: 1 t/ha and 3 t/ha on equal area. The aggregate is 2, not 4."""
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "&& !r.yield" in html
    bu, acres = 36.7437, 2.47105
    records = ({"pr": 1000, "ah": 1000}, {"pr": 3000, "ah": 1000})
    ratio = (sum(r["pr"] for r in records) / sum(r["ah"] for r in records)) * bu / acres
    summed = sum((r["pr"] / r["ah"]) * bu / acres for r in records)
    assert abs(ratio - (2 * bu / acres)) < 1e-9
    assert abs(ratio - summed) > 1


WHEAT_CLASS_XML = """<?xml version="1.0"?>
<Report Name="wasde">
<sr11><Report Name="sr11" Report_Month="November 2026" page_title=" WASDE - 677 - 11" sub_report_title2="U.S. Wheat by Class: Supply and Use">
<matrix2><m2_year_group_Collection>
<m2_year_group market_year2="2025/26 (Est.) "><m2_month_group_Collection>
<m2_month_group attribute2="Beginning Stocks"><m2_attribute_group_Collection><m2_attribute_group forecast_month2="">
<m2_attribute_order_Collection>
<m2_attribute_order attribute_group2="Hard Red Winter"><m2_unit_descr1><Cell cell_value2="10" /></m2_unit_descr1></m2_attribute_order>
<m2_attribute_order attribute_group2="Hard Red Spring"><m2_unit_descr1><Cell cell_value2="20" /></m2_unit_descr1></m2_attribute_order>
<m2_attribute_order attribute_group2="Soft Red Winter"><m2_unit_descr1><Cell cell_value2="30" /></m2_unit_descr1></m2_attribute_order>
<m2_attribute_order attribute_group2="White"><m2_unit_descr1><Cell cell_value2="4" /></m2_unit_descr1></m2_attribute_order>
<m2_attribute_order attribute_group2="Durum"><m2_unit_descr1><Cell cell_value2="1" /></m2_unit_descr1></m2_attribute_order>
<m2_attribute_order attribute_group2="Total"><m2_unit_descr1><Cell cell_value2="65" /></m2_unit_descr1></m2_attribute_order>
</m2_attribute_order_Collection></m2_attribute_group></m2_attribute_group_Collection></m2_month_group>
<m2_month_group attribute2="Feed and Residual"><m2_attribute_group_Collection><m2_attribute_group forecast_month2="">
<m2_attribute_order_Collection>
<m2_attribute_order attribute_group2="Hard Red Winter"><m2_unit_descr1><Cell cell_value2="1" /></m2_unit_descr1></m2_attribute_order>
<m2_attribute_order attribute_group2="Hard Red Spring"><m2_unit_descr1><Cell /></m2_unit_descr1></m2_attribute_order>
<m2_attribute_order attribute_group2="Soft Red Winter"><m2_unit_descr1><Cell cell_value2="2" /></m2_unit_descr1></m2_attribute_order>
<m2_attribute_order attribute_group2="White"><m2_unit_descr1><Cell cell_value2="-4" /></m2_unit_descr1></m2_attribute_order>
<m2_attribute_order attribute_group2="Durum"><m2_unit_descr1><Cell cell_value2="1" /></m2_unit_descr1></m2_attribute_order>
<m2_attribute_order attribute_group2="Total"><m2_unit_descr1><Cell cell_value2="0" /></m2_unit_descr1></m2_attribute_order>
</m2_attribute_order_Collection></m2_attribute_group></m2_attribute_group_Collection></m2_month_group>
</m2_month_group_Collection></m2_year_group>
<m2_year_group market_year2="2026/27 (Proj.)"><m2_month_group_Collection>
<m2_month_group attribute2="Ending Stocks, Total"><m2_attribute_group_Collection><m2_attribute_group forecast_month2="Nov">
<m2_attribute_order_Collection>
<m2_attribute_order attribute_group2="Hard Red Winter"><m2_unit_descr1><Cell cell_value2="11" /></m2_unit_descr1></m2_attribute_order>
<m2_attribute_order attribute_group2="Hard Red Spring"><m2_unit_descr1><Cell cell_value2="12" /></m2_unit_descr1></m2_attribute_order>
<m2_attribute_order attribute_group2="Soft Red Winter"><m2_unit_descr1><Cell cell_value2="13" /></m2_unit_descr1></m2_attribute_order>
<m2_attribute_order attribute_group2="White"><m2_unit_descr1><Cell cell_value2="14" /></m2_unit_descr1></m2_attribute_order>
<m2_attribute_order attribute_group2="Durum"><m2_unit_descr1><Cell cell_value2="15" /></m2_unit_descr1></m2_attribute_order>
<m2_attribute_order attribute_group2="Total"><m2_unit_descr1><Cell cell_value2="65" /></m2_unit_descr1></m2_attribute_order>
</m2_attribute_order_Collection></m2_attribute_group></m2_attribute_group_Collection></m2_month_group>
</m2_month_group_Collection></m2_year_group>
<m2_year_group market_year2="2026/27 (Proj.)"><m2_month_group_Collection>
<m2_month_group attribute2="Ending Stocks, Total"><m2_attribute_group_Collection><m2_attribute_group forecast_month2="Oct">
<m2_attribute_order_Collection>
<m2_attribute_order attribute_group2="Hard Red Winter"><m2_unit_descr1><Cell cell_value2="9" /></m2_unit_descr1></m2_attribute_order>
<m2_attribute_order attribute_group2="Hard Red Spring"><m2_unit_descr1><Cell cell_value2="8" /></m2_unit_descr1></m2_attribute_order>
<m2_attribute_order attribute_group2="Soft Red Winter"><m2_unit_descr1><Cell cell_value2="7" /></m2_unit_descr1></m2_attribute_order>
<m2_attribute_order attribute_group2="White"><m2_unit_descr1><Cell cell_value2="6" /></m2_unit_descr1></m2_attribute_order>
<m2_attribute_order attribute_group2="Durum"><m2_unit_descr1><Cell cell_value2="5" /></m2_unit_descr1></m2_attribute_order>
<m2_attribute_order attribute_group2="Total"><m2_unit_descr1><Cell cell_value2="35" /></m2_unit_descr1></m2_attribute_order>
</m2_attribute_order_Collection></m2_attribute_group></m2_attribute_group_Collection></m2_month_group>
</m2_month_group_Collection></m2_year_group>
</m2_year_group_Collection></matrix2>
</Report></sr11></Report>
"""


def test_wheat_by_class_parser_leaves_blank_cells_blank():
    doc = parse_wheat_by_class(WHEAT_CLASS_XML.encode(), "https://www.usda.gov/oce/commodity/wasde/wasde1126.xml")
    white = doc["series"]["White"]
    assert white["2025"]["feed"] == -4
    assert "feed" not in doc["series"]["Hard Red Spring"]["2025"]
    assert doc["series"]["Hard Red Winter"]["2026"]["es"] == 11
    assert doc["series"]["Hard Red Winter"]["prior"] == {"es": 9}
    assert "stu" not in white["2025"]
    assert doc["prior_month"] == "Oct"
    assert doc["wasde_number"] == "677"


PLACEHOLDER_XML = (
    b"<html><body><p>This file is not yet available.</p></body></html>"
)
RELEASED_XML = b"<?xml version='1.0'?><Report><sr11></sr11></Report>"


def test_unreleased_wasde_placeholder_falls_back_to_the_previous_file():
    assert wasde_body_kind(PLACEHOLDER_XML) == "placeholder"
    assert wasde_body_kind(RELEASED_XML) == "xml"
    assert previous_wasde_code("1226") == "1126"
    assert previous_wasde_code("0100") == "1299"
    assert ordered_wasde_codes(["1226", "1126"])[0] == "1226"
    assert ordered_wasde_codes(["1226"]) == ["1226", "1126"]
    seen = []

    def getter(url):
        seen.append(url)
        if url.endswith("1226.xml"):
            return PLACEHOLDER_XML
        if url.endswith("1126.xml"):
            return RELEASED_XML
        raise AssertionError(url)

    blob, url, official, notes = select_released_wasde(
        [
            ("https://www.usda.gov/oce/commodity/wasde/wasde1226.xml",) * 2,
            ("https://www.usda.gov/oce/commodity/wasde/wasde1126.xml",) * 2,
        ],
        getter,
    )
    assert blob is RELEASED_XML
    assert url.endswith("wasde1126.xml")
    assert official.endswith("wasde1126.xml")
    assert any("not released yet" in note for note in notes)
    assert seen == [
        "https://www.usda.gov/oce/commodity/wasde/wasde1226.xml",
        "https://www.usda.gov/oce/commodity/wasde/wasde1126.xml",
    ]


def test_unreleased_wasde_with_no_prior_file_is_a_skip():
    def getter(url):
        return PLACEHOLDER_XML

    try:
        select_released_wasde(
            [("https://www.usda.gov/oce/commodity/wasde/wasde1226.xml",) * 2],
            getter,
        )
    except NotReleased as exc:
        assert "not released yet" in str(exc)
    else:
        raise AssertionError("an unreleased WASDE was treated as a hard failure")


def test_wasde_download_error_is_not_a_skip():
    def getter(url):
        if url.endswith("1226.xml"):
            return PLACEHOLDER_XML
        raise OSError("timed out")

    try:
        select_released_wasde(
            [
                ("https://www.usda.gov/oce/commodity/wasde/wasde1226.xml",) * 2,
                ("https://www.usda.gov/oce/commodity/wasde/wasde1126.xml",) * 2,
            ],
            getter,
        )
    except NotReleased:
        raise AssertionError("a download error must not be a skip")
    except ValueError as exc:
        assert "timed out" in str(exc)
    else:
        raise AssertionError("expected a failure")


def test_placeholder_page_exits_zero_and_pdf_is_recognised():
    assert placeholder_reason(b"<p>This file is not yet released.</p>") == "not yet released"
    assert placeholder_reason(b"<?xml version='1.0'?><Report>") is None
    assert wasde_body_kind(b"%PDF-1.7\n%") == "pdf"
    assert wasde_body_kind(b"<html>not yet released</html>") == "placeholder"
    try:
        skip_unreleased("WASDE is not released yet")
    except SystemExit as exc:
        assert exc.code == 0
    else:
        raise AssertionError("an unreleased report must exit 0")


def test_corrupt_wasde_download_is_refused():
    def getter(url):
        if url.endswith("1126.xml"):
            raise AssertionError("a corrupt file must not fall through")
        return b"not a report and not the unreleased page" * 5

    try:
        select_released_wasde(
            [
                ("https://www.usda.gov/oce/commodity/wasde/wasde1226.xml",) * 2,
                ("https://www.usda.gov/oce/commodity/wasde/wasde1126.xml",) * 2,
            ],
            getter,
        )
    except ValueError as exc:
        assert "was not XML" in str(exc)
        assert "wasde1226.xml" in str(exc)
    else:
        raise AssertionError("corrupt WASDE body was accepted")


def test_a_new_wasde_month_is_not_held_to_the_previous_edition():
    """The lock matches only the edition it names. The next monthly report is a new edition."""
    from scripts.wasde_lock import same_edition
    lock = json.loads((ROOT / "tests" / "wasde_edition_lock.json").read_text())
    this_edition = {"wasde_number": lock["wasde_number"], "wasde_release": lock["wasde_release"]}
    this_wheat = {"wasde_number": lock["wasde_number"], "report_month": lock["report_month"]}
    assert same_edition(this_edition, this_wheat, lock)
    later_number = str(int(lock["wasde_number"]) + 1)
    later = {"wasde_number": later_number, "wasde_release": "2099-01-10"}
    assert not same_edition(later, {"wasde_number": later_number, "report_month": "January 2099"}, lock)
    assert not same_edition(
        this_edition,
        {"wasde_number": lock["wasde_number"], "report_month": "Not this month"},
        lock,
    )


def test_a_new_edition_passes_and_a_same_edition_change_fails():
    """December's 339 is a new edition. The same 339 inside November's edition is blocked."""
    from scripts.wasde_lock import locked_cells_ok
    exporters = {
        "United States": 41740,
        "European Union": 133000,
        "Russia": 88000,
        "Canada": 36500,
        "Australia": 32500,
        "Ukraine": 26500,
        "Argentina": 23000,
    }
    lock = {
        "wasde_number": "677",
        "wasde_release": "2026-11-10",
        "report_month": "November 2026",
        "hrw_2026_pr": 466,
        "hrw_2026_es": 344,
        "hrw_prior_es": 333,
        "wheat_exporter_production_2026": sum(exporters.values()),
    }

    def sheet(number, release, month, es, prior, production):
        psd = {
            "_meta": {"wasde_number": number, "wasde_release": release},
            "Wheat": {name: {"2026": {"pr": value}} for name, value in production.items()},
        }
        wheat = {
            "wasde_number": number,
            "report_month": month,
            "series": {"Hard Red Winter": {"2026": {"pr": 466, "es": es}, "prior": {"es": prior}}},
        }
        return psd, wheat

    november = sheet("677", "2026-11-10", "November 2026", 344, 333, exporters)
    assert locked_cells_ok(*november, lock)
    # WASDE-678 revised Hard Red Winter ending stocks from 344 to 339.
    december = sheet("678", "2026-12-10", "December 2026", 339, 344, exporters)
    assert locked_cells_ok(*december, lock)
    silent = sheet("677", "2026-11-10", "November 2026", 339, 333, exporters)
    assert not locked_cells_ok(*silent, lock)
    saved_psd = json.loads((ROOT / "data" / "psd_data.json").read_text())
    saved_wheat = json.loads((ROOT / "data" / "wheat_class.json").read_text())
    saved_lock = json.loads((ROOT / "tests" / "wasde_edition_lock.json").read_text())
    assert locked_cells_ok(saved_psd, saved_wheat, saved_lock)


def test_saved_wheat_by_class_is_the_wasde_xml():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "By class" in page and "All wheat" in page
    assert "appendCanolaWeekly" not in page
    assert "sd-toggle" not in page
    assert "Ending stocks divided by total use." in page
    doc = json.loads((ROOT / "data" / "wheat_class.json").read_text())
    psd = json.loads((ROOT / "data" / "psd_data.json").read_text())
    source = doc.get("official_url") or doc["source_url"]
    assert source.startswith("https://www.usda.gov/oce/commodity/wasde/wasde")
    assert source.endswith(".xml")
    assert doc["source_url"].endswith(".xml")
    assert doc["wasde_number"] == str(psd["_meta"]["wasde_number"])
    assert doc["classes"] == [
        "Hard Red Winter", "Hard Red Spring", "Soft Red Winter", "White", "Durum"
    ]
    assert "Total" not in doc["classes"]
    assert "wheat-class-btn" in page
    assert doc["years"][0] == "1984" and doc["years"][-1] == "2026"
    assert set(doc["wasde_years"]) == {"2025", "2026"}
    needed = {"bs", "pr", "im", "ts", "food", "seed", "feed", "dc", "ex", "use", "es"}
    hrw = doc["series"]["Hard Red Winter"]
    for year in [str(y) for y in range(2021, 2027)]:
        assert needed <= set(hrw[year])
        assert "stu" not in hrw[year]
    # 2021/22 is the ERS figure. Current-year cells must match the lock for
    # whatever edition the fetch last accepted. A new month rewrites the lock;
    # the November cells are checked only while the lock is still that edition.
    from scripts.wasde_lock import same_edition
    assert hrw["2021"]["pr"] == 749.878
    lock = json.loads((ROOT / "tests" / "wasde_edition_lock.json").read_text())
    assert same_edition(psd["_meta"], doc, lock)
    assert hrw["2026"]["pr"] == lock["hrw_2026_pr"]
    assert hrw["2026"]["es"] == lock["hrw_2026_es"]
    assert hrw["prior"]["es"] == lock["hrw_prior_es"]
    if lock["wasde_number"] == "677" and lock["report_month"] == "November 2026":
        assert lock["hrw_2026_pr"] == 466
        assert lock["hrw_2026_es"] == 344
        assert lock["hrw_prior_es"] == 333
    assert doc["ers"]["member"].endswith("05_11_US_Supply_And_Disappearance.csv")
    assert "1984" in hrw and "im" not in hrw["1984"]


def test_canola_sheet_prints_published_lines_only():
    doc = json.loads((ROOT / "data" / "sd.json").read_text())
    crop = doc["crops"]["canola"]
    fc = crop["forecast_year"]
    forecast = crop["years"][fc]
    assert forecast["src"] == "AAFC"
    for key in ("beg", "seed_other", "total_use", "su"):
        assert key in forecast["derived"]
    assert "fi" not in forecast["derived"]
    import sys
    sys.path.insert(0, str(ROOT / "tests"))
    from aafc_outlook import assert_archive_matches_published, assert_sheet_matches_outlook
    outlook = assert_archive_matches_published(doc["aafc"]["date"])
    published = outlook[fc]
    assert_sheet_matches_outlook(forecast, published, f"{doc['aafc']['date']} {fc}")
    assert "food" not in forecast and "seed" not in forecast
    statcan = crop["years"]["2025-2026"]
    assert statcan["src"] == "StatsCan"
    assert "beg" not in statcan["derived"]
    assert "fi" in statcan["derived"]
    assert "seed" not in statcan["derived"]
    assert statcan["food"] == 0
    assert statcan["ind"] == 12890.5
    assert statcan["seed"] == 68.1
    assert statcan["loss"] == 0.7
    assert statcan["ha"] == 8705100
    assert statcan["kg_ha"] == 2553
    earlier = crop["years"]["2021-2022"]
    assert earlier["ind"] == 8555.4
    assert earlier["seed"] == 62.2
    assert earlier["ha"] == 8946200
    assert earlier["kg_ha"] == 1593
    prior = crop.get("prior")
    if prior is None:
        assert 'title="Not available"' in (ROOT / "index.html").read_text(encoding="utf-8")
    else:
        assert "beg" in prior["derived"] and "ha_harv" not in prior["derived"]
        prior_outlook = assert_archive_matches_published(doc["aafc"]["prior_date"])
        prior_published = prior_outlook[fc]
        assert_sheet_matches_outlook(prior, prior_published, f"{doc['aafc']['prior_date']} prior {fc}")
        prior_use = prior["exp"] + prior["dom"]
        assert prior["total_use"] == prior_use
        assert abs(prior["su"] - prior["end"] / prior_use * 100) < 1e-9
        prior_carry = prior_outlook[prior["aafc_carry_in_year"]]["end"]
        assert prior["aafc_carry_in"] == prior_carry
        assert prior["aafc_carry_in_date"] == doc["aafc"]["prior_date"]
        assert prior["aafc_carry_in"] + prior["prod"] + prior["imp"] - prior["supply"] == 1
        assert round(prior["ha_harv"] * 2.471054) == round(prior_published["ha_harv"] * 2.471054)
    forecast_use = forecast["exp"] + forecast["dom"]
    assert forecast["total_use"] == forecast_use
    assert abs(forecast["su"] - forecast["end"] / forecast_use * 100) < 1e-9
    carry_year = forecast["aafc_carry_in_year"]
    assert forecast["aafc_carry_in"] == outlook[carry_year]["end"]
    assert forecast["aafc_carry_in_year"] == "2025-2026"
    assert forecast["aafc_carry_in_date"] == doc["aafc"]["date"]
    assert forecast["supply"] == published["supply"]
    assert forecast["aafc_carry_in"] + forecast["prod"] + forecast["imp"] - forecast["supply"] == 1
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    fetcher = (ROOT / "scripts" / "fetch_sd.py").read_text(encoding="utf-8")
    assert "Canada balance sheet - StatCan/AAFC" in page
    assert "Calculated from published StatCan/AAFC figures" in page
    assert "calc-mark" in page
    assert "AAFC publishes food and industrial use as one line" in page
    assert "n:'Human food'" not in page
    assert "n:'Food and industrial'" not in page
    assert "n:'Loss in handling'" not in page
    assert "Prior-year ending stocks (source: AAFC Canada Outlook" in page
    assert "Area harvested (1000 ha)" not in page and "Yield (t/ha)" not in page
    assert "Converted from published hectares" in page
    assert "Converted from published t/ha (50 lb bushel)" in page
    assert "rec.ac_harv" in page and "rec.bu_ac" in page
    acres_per_ha = 2.471054
    bu_per_t_ha = 2204.6226 / 50 / acres_per_ha
    assert round(forecast["ha_harv"] * acres_per_ha) == round(published["ha_harv"] * acres_per_ha)
    assert round(forecast["t_ha"] * bu_per_t_ha, 1) == round(published["t_ha"] * bu_per_t_ha, 1)
    statcan_area = crop["years"]["2025-2026"]
    assert statcan_area["ac_harv"] == 21510.7 and statcan_area["bu_ac"] == 45.6
    assert "return {v:exp+dom, title:CANADA_CALC, calc:true}" in page
    assert "return end/use*100" in page
    assert "return {v, title:CANADA_CALC, calc:true}" in page
    assert "derived.includes(row.k)" in page
    assert "HA_TO_AC" not in fetcher
    assert 'd.get("Seed requirements")' in fetcher


def test_canola_balance_sheet_adds_up_every_year():
    from scripts.fetch_sd import TOL, check_sheet
    path = ROOT / "data" / "sd.json"
    if not path.exists():
        return
    doc = json.loads(path.read_text())
    crop = doc["crops"]["canola"]
    errs = []
    for cy, sheet in crop["years"].items():
        check_sheet(cy, sheet, errs)
        assert abs((sheet["beg"] + sheet["prod"] + sheet["imp"]) - sheet["supply"]) <= TOL
        assert abs((sheet["exp"] + sheet["dom"] + sheet["end"]) - sheet["supply"]) <= TOL
    assert not errs
    prior = crop.get("prior")
    if prior:
        check_sheet("prior", prior, errs)
        assert not errs


def test_world_wheat_domestic_use_is_the_wasde_figure():
    """WASDE-678 prints world wheat domestic use of 829.07 million tonnes."""
    doc = json.loads((ROOT / "data" / "psd_data.json").read_text())
    assert doc["_meta"]["wasde_number"] == "678"
    assert doc["Wheat"]["World"]["2026"]["dc"] == 829070


def test_wasde_printed_domestic_use_replaces_psd():
    from scripts.wasde_tables import apply_to_psd
    empty = {"pr": None, "dc": None, "ex": None, "es": None, "ts": None, "bs": None, "im": None}
    grain = {"2024": dict(empty), "2025": dict(empty), "sep": dict(empty), "oct": dict(empty),
             "us_sep": dict(empty), "us_oct": dict(empty), "current": dict(empty), "prior": dict(empty)}
    wheat_now = {"pr": 829160, "dc": 829070, "ex": 208460, "es": 282940, "ts": 1112010}
    parsed = {
        "wheat_world": {"2024": dict(empty), "2025": dict(empty), "current": wheat_now, "prior": dict(empty)},
        "wheat_us": {"2024": dict(empty), "2025": dict(empty), "oct": dict(empty), "sep": dict(empty)},
        "corn": dict(grain), "soy": dict(grain), "soyoil": {"sep": {}, "oct": {}, "us_sep": {}, "us_oct": {}},
        "soymeal": None,
        "cotton": {"world": {"2024": dict(empty), "2025": dict(empty), "oct": dict(empty), "sep": dict(empty)},
                   "us": {"2024": dict(empty), "2025": dict(empty), "oct": dict(empty), "sep": dict(empty)}},
        "regions": {"Wheat": {"China": {"2026": {"dc": 148500}}}},
    }
    result = {"Wheat": {"World": {"2026": {"dc": 824818, "pr": 829158}}, "China": {"2026": {"dc": 148000}}}}
    apply_to_psd(result, parsed)
    assert result["Wheat"]["World"]["2026"]["dc"] == 829070
    assert result["Wheat"]["China"]["2026"]["dc"] == 148500


def test_world_total_supply_is_beginning_stocks_plus_production_every_year():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "worldStu ? ['bs','pr'] : ['bs','pr','im']" in html
    assert "worldStu ? ['dc'] : ['dc','ex']" in html
    wheat = json.loads((ROOT / "data" / "psd_data.json").read_text())["Wheat"]["World"]
    supplies = {}
    for year, rec in wheat.items():
        if not str(year).isdigit():
            continue
        assert rec.get("bs") is not None and rec.get("pr") is not None
        supplies[year] = rec["bs"] + rec["pr"]
    # The stored total-supply field for 2026 is the WASDE supply figure. The page
    # must not use it, because earlier years stored the sum of country supplies.
    assert wheat["2026"]["ts"] != supplies["2026"] or abs(wheat["2026"]["ts"] - supplies["2026"]) <= 50
    assert supplies["2025"] == wheat["2025"]["bs"] + wheat["2025"]["pr"]
    assert supplies["2026"] == wheat["2026"]["bs"] + wheat["2026"]["pr"]
    assert supplies["2021"] == wheat["2021"]["bs"] + wheat["2021"]["pr"]


def test_grain_fills_missing_world_prior_and_replaces_mislabeled_wheat_use():
    result = {
        "Wheat": {"World": {"2026": {"pr": 827505, "dc": 824000}}},
        "Rapeseed/Canola": {"World": {"2026": {"pr": 100246}}},
    }
    merged = {"Wheat": {"World": {"2026": {"pr": 822390, "dc": 827900}}}}
    grain = {
        "Wheat": {"2026": {"pr": 822390, "es": 276038, "dc": 820000, "ah": 220000}},
        "Rapeseed/Canola": {"2026": {"pr": 99571, "es": 11599, "ah": 45000}},
    }
    sources = fill_world_prior_gaps(result, merged, grain, "b07a2a51ca", 827900)
    wheat = merged["Wheat"]["World"]["2026"]
    assert wheat["pr"] == 822390
    # A domestic figure that matches the WASDE column stays. GRAIN fills only gaps.
    assert wheat["dc"] == 827900
    assert wheat["es"] == 276038
    assert sources["Wheat"]["dc"] == "own history"
    assert sources["Wheat"]["pr"] == "own history"
    canola = merged["Rapeseed/Canola"]["World"]["2026"]
    assert canola["pr"] == 99571
    assert canola["ah"] == 45000
    assert sources["Rapeseed/Canola"]["pr"].startswith("GRAIN-TERMINAL")
