"""Alternate products use exact timestamps and do not silently retain duplicates."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from scripts.story.audit_pacific_alternates import compare_exact, parse_coops

START = datetime(2011, 1, 1, 0, 0, 15, tzinfo=UTC)
STOP = START + timedelta(hours=36)


def payload(*data: dict[str, str]) -> bytes:
    """Synthetic NOAA GMT JSON."""
    return json.dumps(
        {"metadata": {"id": "1", "name": "Synthetic", "lat": "1", "lon": "2"}, "data": data}
    ).encode()


def test_exact_and_unique_numeric_overlap_only() -> None:
    baseline = parse_coops(
        payload(
            {"t": "2011-01-01 00:00", "v": "9.9"},
            {"t": "2011-01-01 00:01", "v": "0.4"},
            {"t": "2011-01-01 00:02", "v": "0.9"},
            {"t": "2011-01-01 00:03", "v": "1.2"},
            {"t": "2011-01-01 00:04:01", "v": "1.4"},
        ),
        "1",
        START,
        STOP,
        "one_minute_water_level",
    )
    alternate = parse_coops(
        payload(
            {"t": "2011-01-01 00:01", "v": "0.5", "f": "1,0,0,0", "q": "p"},
            {"t": "2011-01-01 00:02", "v": "1.0"},
            {"t": "2011-01-01 00:02", "v": ""},
            {"t": "2011-01-01 00:03", "v": "1.5"},
            {"t": "2011-01-01 00:04", "v": "1.6"},
        ),
        "1",
        START,
        STOP,
        "one_minute_water_level",
    )
    assert baseline.qc["outside_window_rows"] == 1
    assert alternate.qc["expected_bins"] == 2160
    assert alternate.qc["duplicate_timestamp_excess"] == 1
    assert alternate.qc["usable_bins"] == 3
    assert alternate.qc["rows_with_provider_flags_in_window"] == 1
    result = compare_exact(baseline, alternate)
    assert result["exact_overlap_count"] == 2
    assert result["median_alternate_minus_reference_m"] == pytest.approx(0.2)


def test_provider_error_and_station_identity() -> None:
    denied = parse_coops(b'{"error":{"message":"No data"}}', "1", START, STOP, "water_level")
    assert denied.state == "provider_error"
    assert not denied.values
    assert denied.qc["expected_bins"] == 360
    with pytest.raises(ValueError, match="station"):
        parse_coops(payload(), "2", START, STOP, "water_level")
