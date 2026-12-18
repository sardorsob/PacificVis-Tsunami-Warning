from datetime import date, datetime

import pytest

from scripts.story.audit_pacific_dart import (
    historical_deployment,
    parse_telemetry,
    summarize_telemetry,
    window_date_fields,
)


def test_window_dates_keep_inventory_tz_unknown_and_distinguish_margin_status() -> None:
    origin = datetime.fromisoformat("2004-09-05T02:00:00Z")
    fields = window_date_fields(origin, date(2004, 9, 4), date(2004, 9, 6))
    assert fields["window_start_utc"] == "2004-09-04T20:00:00+00:00"
    assert fields["window_stop_utc"] == "2004-09-06T08:00:00+00:00"
    assert (fields["start_date_margin_days"], fields["stop_date_margin_days"]) == (0, 0)
    assert fields["window_date_relation"] == "touches_inventory_boundary_date"
    assert (
        window_date_fields(origin, date(2004, 9, 3), date(2004, 9, 7))["window_date_relation"]
        == "strictly_inside_inventory_dates"
    )
    assert (
        window_date_fields(origin, date(2004, 9, 4), date(2004, 9, 5))["window_date_relation"]
        == "crosses_inventory_boundary_date"
    )


def test_historical_position_keeps_serial_and_distinct_wmo_group_fields() -> None:
    record = dict(
        id="d157_19980703to19990513",
        group="46403",
        parentGroup="46499",
        className="report_15sec",
        start="1998-07-03",
        end="1999-05-13",
        latitude=45.1,
        longitude=-129.2,
    )
    deployment = historical_deployment(record)
    assert deployment.id == "d157_19980703to19990513"
    assert (deployment.group, deployment.parent_group) == ("46403", "46499")
    assert (deployment.lon, deployment.lat) == (-129.2, 45.1)
    with pytest.raises(ValueError, match="coordinates"):
        historical_deployment({**record, "latitude": 120})


def test_telemetry_distinguishes_missing_duplicates_modes_and_stop_boundary() -> None:
    samples = parse_telemetry(
        b"#YY MM DD hh mm ss T HEIGHT\n#yr mo dy hr mn s - m\n"
        b"2018 01 01 00 00 00 1 9999.000\n"
        b"2018 01 01 00 00 15 2 4500.123\n"
        b"2018 01 01 00 00 15 3 4500.124\n"
        b"2018 01 01 00 01 00 2 4500.500\n"
        b"2018 01 01 00 02 00 2 4500.600\n",
        2018,
    )
    start, stop = (datetime.fromisoformat(f"2018-01-01T00:{t}:00Z") for t in ("00", "02"))
    result = summarize_telemetry(samples, start, stop)
    assert result["window_rows"] == 4
    assert result["window_unique_timestamps"] == 3
    assert result["window_valid_height_unique_timestamps"] == 2
    assert result["window_height_9999_rows"] == 1
    assert result["window_mode_counts_json"] == '{"1":1,"2":2,"3":1}'
    assert result["window_max_valid_height_gap_s"] == 45
    assert result["quality_flag_status"] == "not_present_in_telemetry_header"


def test_older_header_is_recognized_but_other_columns_are_not_guessed() -> None:
    assert (
        len(
            parse_telemetry(b"YYYY MM DD hh mm ss T HEIGHT\n2004 01 01 00 00 00 1 4500.050\n", 2004)
        )
        == 1
    )
    with pytest.raises(ValueError, match="header"):
        parse_telemetry(b"YYYY MM DD hh mm T HEIGHT\n", 2004)
