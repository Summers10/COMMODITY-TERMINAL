"""Parsers for the weather glance. No network."""
from datetime import date

from datetime import date, timedelta
from pathlib import Path

from scripts.fetch_weather import (
    REGIONS,
    build_station,
    parse_enso_status,
    parse_nino_week,
    parse_usdm_csv,
    pct_of_normal,
)


def test_research_stations_are_the_kept_set():
    labels = [r[1] for r in REGIONS]
    regions = [r[2] for r in REGIONS]
    assert len(labels) == len(set(labels))
    assert len(regions) == len(set(regions))
    for banned in ("Varginha, MG", "Ribeirão Preto, SP", "Daloa, CI", "York, NE", "Rio Verde, GO", "Pekanbaru, Riau ID", "Grande Prairie, AB", "Regina, SK"):
        assert banned not in labels
    for required in ("Iowa", "Mato Grosso", "Paraná", "Rio Grande do Sul", "Buenos Aires", "Córdoba", "Santa Fe", "Saskatchewan", "France", "Poland", "Russia South", "Russia Volga", "Western Australia", "South Australia"):
        assert required in regions
    assert {r[0] for r in REGIONS}.isdisjoint({"Coffee", "Sugar", "Cocoa"})


def test_nino_week_reads_the_latest_anomaly():
    text = """
                Nino1+2      Nino3        Nino34        Nino4
 Week          SST SSTA     SST SSTA     SST SSTA     SST SSTA
 02SEP1981     20.6-0.1     24.8-0.1     26.5-0.2     28.3-0.3
 11NOV2026     27.1 5.4     29.4 4.3     29.9 3.2     29.9 1.3
"""
    assert parse_nino_week(text) == ("2026-11-11", 3.2)


def test_enso_status_is_the_alert_line():
    page = "<p>ENSO Alert System Status: El Niño Advisory &nbsp; Synopsis: something</p>"
    assert parse_enso_status(page) == "El Niño Advisory"


def test_usdm_d1_is_the_cumulative_percent_and_the_weekly_change():
    text = (
        "MapDate,StateAbbreviation,None,D0,D1,D2,D3,D4,ValidStart,ValidEnd,StatisticFormatID\n"
        "20261117,ND,40,60,22.5,10,1,0,2026-11-17,2026-11-23,1\n"
        "20261110,ND,42,58,25.0,11,1,0,2026-11-10,2026-11-16,1\n"
    )
    got = parse_usdm_csv(text)
    assert got["code"] == "ND"
    assert got["d1_pct"] == 22.5
    assert got["change"] == -2.5
    assert got["week"] == "2026-11-17"


def test_station_stores_high_and_low_for_each_window():
    today = date.today()
    series = {}
    for offset, tmax, tmin in ((-1, 20, 8), (1, 24, 11), (8, 5, -2)):
        series[(today + timedelta(days=offset)).isoformat()] = {"tmax": tmax, "tmin": tmin, "precip": 1}
    got = build_station(
        ("Canada", "Test", "Test region", 50.0, -100.0, None),
        series,
        {},
        {"outlook_temp_dep_c": None, "outlook_precip_pct_normal": None},
    )
    assert got["temp_7d_hi_c"] == 20
    assert got["temp_7d_lo_c"] == 8
    assert got["temp_fc_1_7_hi_c"] == 24
    assert got["temp_fc_1_7_lo_c"] == 11
    assert got["temp_fc_8_14_hi_c"] == 5
    assert got["temp_fc_8_14_lo_c"] == -2


def test_page_shows_high_low_and_millimetres_not_the_14_day_column():
    page = (Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")
    assert "temp_fc_1_7_hi_c" in page
    assert "temp_7d_hi_c" in page
    assert "fmtMm(d.precip_90d_mm)" in page
    assert "fmtMm(d.precip_fc_1_7_mm)" in page
    assert "cols:['Hi / lo']" not in page
    assert "Legend and method" not in page
    assert "outlook_temp_dep_c" in page


def test_percent_of_normal_does_not_invent_a_value():
    assert pct_of_normal(None, 10) is None
    assert pct_of_normal(10, 0) is None
    assert pct_of_normal(15, 10) == 150
