"""Checks for the independent JMA archive reconciliation."""

import csv
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    ("observed", "travel", "elapsed", "residual", "status", "hour"),
    [
        ("010130", "0330", 12599.5, -0.5, "binned", 3),
        ("010000", "0100", 7199.5, 3599.5, "travel_discrepancy", None),
        ("302200", "0000", -0.5, -0.5, "outside_window", None),
        ("020400", "3000", 107999.5, -0.5, "binned", 29),
        ("020401", "3001", 108059.5, -0.5, "outside_window", None),
        ("0100  ", "", None, None, "hour", None),
        ("01    ", "", None, None, "day", None),
        ("      ", "", None, None, "blank", None),
        ("010130", "0360", 12599.5, None, "invalid_travel", None),
        ("010130", "", 12599.5, None, "missing_travel", None),
    ],
)
def test_clock_uses_native_elapsed_before_hour_floor(
    observed: str,
    travel: str,
    elapsed: float | None,
    residual: float | None,
    status: str,
    hour: int | None,
) -> None:
    from scripts.story.validate_pacific_clocks import clock, observed_time

    origin = datetime(2003, 9, 30, 13, 0, 0, 500000, tzinfo=UTC)
    precision, stamp = observed_time(origin, observed)
    result = clock(origin, precision, stamp, travel)
    assert result == (elapsed, residual, status, hour)
    if observed == "010130":
        assert stamp == datetime(2003, 9, 30, 16, 30, tzinfo=UTC)


def test_inclusive_travel_tolerance_and_exclusive_window() -> None:
    from scripts.story.validate_pacific_clocks import clock, observed_time

    origin = datetime(2003, 9, 30, 13, 0, tzinfo=UTC)
    assert clock(origin, *observed_time(origin, "302201"), "0000") == (60, 60, "binned", 0)
    assert clock(origin, *observed_time(origin, "020400"), "3000") == (
        108000,
        0,
        "outside_window",
        None,
    )


def test_rejects_changed_pin(tmp_path: Path) -> None:
    from scripts.story.validate_pacific_clocks import checked

    copy = tmp_path / "changed.csv"
    copy.write_text("unreviewed", encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256"):
        checked(copy, "0" * 64)


def test_native_archive_reconciles_frozen_cohort(tmp_path: Path) -> None:
    from scripts.story.validate_pacific_clocks import RAW_ARCHIVE, validate

    root = Path(__file__).resolve().parents[2]
    if not (root / RAW_ARCHIVE).is_file():
        pytest.skip("Pinned ignored JMA archive is not cached")
    validate(root, tmp_path)
    with (tmp_path / "events.csv").open(newline="", encoding="utf-8") as handle:
        events = list(csv.DictReader(handle))
    with (tmp_path / "clocks.csv").open(newline="", encoding="utf-8") as handle:
        clocks = list(csv.DictReader(handle))
    assert len(events) == len({row["event_id"] for row in events}) == 41
    assert len(clocks) == len({row["source_line"] for row in clocks}) == 401
    assert sum(int(row["excluded"]) for row in events) == 200
    assert sum(sum(json.loads(row["bins_json"])) for row in events) == 201
    assert all(len(json.loads(row["bins_json"])) == 30 for row in events)
    ishigaki = next(row for row in events if row["event_id"] == "usp0008mdk")
    assert ishigaki["jma_origin_utc"] == "1998-05-03T23:30:18.630000+00:00"
    assert ishigaki["instruments"] == "10"
    source_line = next(row for row in clocks if row["source_line"] == "65")
    assert source_line["station_code"] == "31101"
    assert source_line["observed_utc"] == "1998-05-04T03:37:00+00:00"
    assert float(source_line["elapsed_seconds"]) == 14801.37
    assert float(source_line["residual_seconds"]) == -18.63
