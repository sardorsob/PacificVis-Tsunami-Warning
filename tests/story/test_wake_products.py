from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest

from scripts.story.check_wake_products import compare_windows, read_product


def test_wake_deltas_use_only_exact_finite_utc_pairs_in_half_open_window() -> None:
    start = datetime(2009, 1, 15, tzinfo=UTC)
    later = start + timedelta(hours=6)
    stop = start + timedelta(hours=12)
    bad = start + timedelta(minutes=12)
    left = {
        start: 1.0,
        bad: float("nan"),
        later: 2.0,
        later + timedelta(seconds=59): 88.0,
        stop: 99.0,
    }
    right = {start: 0.5, bad: 2.0, later: 1.0, later + timedelta(minutes=1): 3.0, stop: 0.0}
    overall, first, second = compare_windows(left, right, start, stop)
    assert (overall["exact_pairs"], overall["median_delta_m"]) == (2, 0.75)
    assert overall["median_span_across_bins_m"] == pytest.approx(0.5)
    assert (first["median_delta_m"], second["median_delta_m"]) == (0.5, 1.0)


def test_archive_disagreeing_epoch_is_excluded_and_off_minute_time_retained(tmp_path: Path) -> None:
    path = tmp_path / "wake_A_2009.015"
    raw = (
        b"Wake_Is.,_USA 1890000 NOS Continuous 19.29 166.618 20090115\n"
        b"NGWLMS m UTC 1 min MLLW NTWC Unfiltered\n"
        b"1_minute_NOS_data_via_GOES\n"
        b"Data Format: SampleTime(epochal 1/1/1970) WaterLevel SampleTime(yyymmddhhmmss)\n"
        b"1231977601 0.804000 20090115000000\n"
        b"1231977659 0.797000 20090115000059\n"
    )
    path.write_bytes(raw)
    series, meta = read_product(path, sha256(raw).hexdigest(), ia=True)
    assert series == {datetime(2009, 1, 15, 0, 0, 59, tzinfo=UTC): 0.797}
    assert meta["disagreeing_clocks"] == 1
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        read_product(path, "0" * 64, ia=True)
