"""Synthetic checks for source-native clocks, unsupported positions and station inventories."""

from typing import Any

import pytest

from analysis.story.modern_evidence import check_inventory, report, station

EVENT = dict(id="sample", noaa=1234, utc="2021-01-31T23:55:01.240Z", lat=0, lon=179.9)
ITEM: dict[str, Any] = dict(
    id=11,
    tsunamiEventId=1234,
    typeMeasurementId=2,
    locationName="Test coast",
    year=2021,
    month=1,
    day=31,
    hour=23,
    minute=55,
    second=1,
    doubtful="y",
    arrDay=1,
    arrHour=0,
    arrMin=5,
    maxWaveArrDay=1,
    maxWaveArrHour=3,
    latitude=0.0,
    longitude=-179.9,
)


def test_native_clocks_stay_separate_across_month_and_date_line() -> None:
    row, place = report(EVENT, ITEM | {"travMins": 10}, "page", "a" * 64)
    assert place and place["distance_km"] == 22.3
    assert place["record_station_id"] is None
    assert row["site_id"] == place["site_id"]
    assert row["origin_offset_seconds"] == -0.24
    assert row["reported_minutes"] is row["reported_utc"] is row["estimate_minutes"] is None
    assert row["source_flags"] == ["doubtful"]
    fields = row["ncei_fields"]
    assert fields["travel"] == {"hours": None, "minutes": 10, "state": "partial_components"}
    assert fields["arrival"]["hour"] == 0
    assert fields["maximum"]["hour"] == 3
    assert fields["maximum"]["minute"] is None
    receipt = dict(count=1, arrival_dhm=1, maximum_dhm=0, doubtful=1, missing_coordinates=0)
    check_inventory([row], receipt)
    with pytest.raises(ValueError, match="accounting"):
        check_inventory([row], receipt | {"maximum_dhm": 1})


def test_native_duration_without_assumed_position_or_station() -> None:
    data = ITEM | dict(latitude=None, longitude=None, travHours=1, travMins=0, doubtful="n")
    row, place = report(EVENT, data, "page", "b" * 64)
    assert place is row["site_id"] is None
    assert row["reported_minutes"] == 60 and row["reported_origin"] == "ncei_native"
    assert row["source_flags"] == []
    assert row["reported_minus_estimate_minutes"] is None
    assert row["ncei_fields"]["coordinates"] == "missing_coordinates"
    assert row["gauge_kind"] == "tide_gauge"


@pytest.mark.parametrize(
    "change",
    [
        {"tsunamiEventId": 1},
        {"minute": 10},
        {"longitude": 181},
        {"latitude": None},
        {"arrMin": 60},
        {"maxWaveArrDay": 0},
        {"travHours": 1, "travMins": 60},
        {"doubtful": "?"},
        {"travHours": 0, "travMins": 0},
    ],
)
def test_reject_unreviewed_changes(change: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        report(EVENT, ITEM | change, "page", "c" * 64)


def test_maximum_only_is_not_an_arrival() -> None:
    item = {k: v for k, v in ITEM.items() if not k.startswith("arr")}
    row, _ = report(EVENT, item | {"maxWaveArrMin": 0}, "page", "d" * 64)
    assert row["reported_minutes"] is row["reported_utc"] is None
    assert row["ncei_fields"]["arrival"]["state"] == "missing_components"
    assert row["ncei_fields"]["maximum"]["state"] == "complete_components"


def test_station_audit_has_no_inferred_clock_or_location() -> None:
    receipt = dict(
        file="dart00123_20250727to20250804_meter.txt",
        samples=4,
        repeated=1,
        flagged_9999=2,
        sha256="d" * 64,
        start="2025-07-28T00:00:00",
    )
    info, coverage = station(receipt, "https://example.org/archive")
    assert info["station_id"] == coverage["station_id"] == "00123"
    assert info["latitude"] is info["longitude"] is None
    assert coverage["time_basis"] == "unknown" and not coverage["playback_allowed"]
    assert coverage["repeated"] == 1 and coverage["flagged_9999"] == 2
    assert coverage["start"] == receipt["start"]
