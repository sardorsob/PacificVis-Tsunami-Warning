import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

from scripts.story.resolve_dart_windows import (
    NDBC_URL,
    parse_capture,
    parse_station_year,
    summarize_window,
)


def test_window_collisions_do_not_admit_conflicting_heights_or_infer_cadence() -> None:
    start = datetime(2018, 1, 1, tzinfo=UTC)
    t10 = start + timedelta(seconds=10)
    t20 = start + timedelta(seconds=20)
    t30 = start + timedelta(seconds=30)
    t35 = start + timedelta(seconds=35)
    stop = start + timedelta(seconds=45)
    samples = [
        (t10, "1", "4500.1", True),
        (t10, "2", "4500.100", True),
        (t20, "1", "4500.1", True),
        (t20, "2", "4500.2", True),
        (t30, "3", "9999.000", False),
        (t35, "2", "4500.4", True),
        (stop, "2", "4500.4", True),
    ]
    result = summarize_window(samples, start, stop)
    assert (result["raw_rows"], result["distinct_raw_timestamps"]) == (6, 4)
    assert (result["duplicate_timestamp_rows"], result["cross_mode_timestamps"]) == (2, 2)
    assert result["conflicting_height_timestamps"] == 1
    assert result["usable_unambiguous_timestamps"] == 2
    assert (
        result["usable_leading_s"],
        result["usable_trailing_s"],
        result["usable_max_interior_s"],
    ) == (10, 10, 25)
    conflicts = json.loads(str(result["conflicts_json"]))
    assert conflicts == [
        {
            "timestamp_utc": t20.isoformat(),
            "readings": [["1", "4500.1", 1], ["2", "4500.2", 1]],
        }
    ]
    modes = json.loads(str(result["mode_stats_json"]))
    assert modes["1"]["conflicting_timestamps"] == 1
    assert modes["2"]["usable_unambiguous_timestamps"] == 2
    assert modes["3"]["usable_unambiguous_timestamps"] == 0
    assert modes["3"]["usable_leading_s"] is None


def test_capture_status_does_not_turn_absent_bytes_or_corrupt_gzip_into_an_empty_window(
    tmp_path: Path,
) -> None:
    cache = Path("cache")
    name = "21413t2018.txt.gz"
    relative = cache / name
    data = b"this is not gzip"
    receipt = dict(
        url=NDBC_URL + name, http_status="200", path=str(relative), sha256=sha256(data).hexdigest()
    )
    assert parse_capture(tmp_path, cache, name, {})[0] == "listed_no_receipt"
    assert parse_capture(tmp_path, cache, name, {**receipt, "http_status": "503"})[0] == (
        "http_capture_failed"
    )
    assert parse_capture(tmp_path, cache, name, receipt)[0] == "receipted_bytes_unavailable"
    (tmp_path / cache).mkdir()
    (tmp_path / relative).write_bytes(data)
    assert parse_capture(tmp_path, cache, name, receipt)[0] == "gzip_decode_error"


def test_off_year_records_are_reported_but_do_not_contaminate_named_year() -> None:
    samples, off_year = parse_station_year(
        b"#YY MM DD hh mm ss T HEIGHT\n#yr mo dy hr mn s - m\n"
        b"2009 01 31 23 45 00 1 3253.636\n"
        b"2007 12 01 00 00 00 1 9999.000\n"
        b"2009 02 01 00 00 00 1 3253.800\n",
        2009,
    )
    assert [sample[0].year for sample in samples] == [2009, 2009]
    assert off_year == {2007: 1}
