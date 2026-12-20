"""ABS canola exports are the published SITC 22261 tonnes, summed by month."""
from scripts.fetch_abs_canola import aggregate, parse_month
import io
import zipfile


def test_month_labels_and_sitc_rows_sum_without_filling_a_gap():
    assert parse_month("October 2026") == "2026-10"
    assert parse_month("Oct 2026") is None
    csv_text = (
        "month,sitc_code,sitc,country_of_destination_code,country_of_destination,"
        "port_of_discharge_code,port_of_discharge,state_of_origin_code,state_of_origin,"
        "port_of_loading_code,port_of_loading,mode_of_transport_code,mode_of_transport,"
        "unit_of_quantity,quantity,gross_weight_tonnes,value_fob_aud\n"
        "October 2026,22261,Rape or colza seeds,JAP,Japan,1,Tokyo,5,Western Australia,1,Fremantle,S,SEA,Kilograms,1000,1.5,10\n"
        "October 2026,22261,Rape or colza seeds,CHIN,China,1,Shanghai,5,Western Australia,1,Fremantle,S,SEA,Kilograms,2000,2.25,20\n"
        "October 2026,22220,Soya beans,JAP,Japan,1,Tokyo,5,Western Australia,1,Fremantle,S,SEA,Kilograms,9000,9,90\n"
        "September 2026,22261,Rape or colza seeds,JAP,Japan,1,Tokyo,5,Western Australia,1,Fremantle,S,SEA,Kilograms,500,0.5,5\n"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("exports.csv", csv_text)
    series, rows_used, missing, name = aggregate(buf.getvalue())
    by = {row["period"]: row for row in series}
    assert rows_used == 3
    assert missing == 0
    assert "colza" in name
    assert by["2026-10"]["tonnes"] == 3.75
    assert by["2026-10"]["rows"] == 2
    assert by["2026-09"]["tonnes"] == 0.5
    assert "2026-08" not in by
