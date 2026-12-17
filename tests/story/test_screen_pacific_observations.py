"""Check record QC without assigning observed tsunami onsets."""

from datetime import UTC, datetime, timedelta

import pytest

from scripts.story import screen_pacific_observations as screen


def test_joined_archive_requires_the_complete_pinned_source_group() -> None:
    a = {"source_id": "a", "sha256": "aa"}
    b = {"source_id": "b", "sha256": "bb"}
    entries: dict[str, screen.Record] = {"a": {"source_sha256": "aa"}, "b": {"source_sha256": "bb"}}
    site: screen.Record = {"source": a, "product": "archive_window"}
    assert screen.served_ids(site, entries, ["b", "a"]) == {"a"}
    site["sources"] = [a, b]
    assert screen.served_ids(site, entries, ["b", "a"]) == {"a", "b"}
    for invalid in ([a], [a, a], [b, a], [a, dict(b, sha256="other")]):
        site["sources"] = invalid
        with pytest.raises(ValueError):
            screen.served_ids(site, entries, ["a", "b"])


def test_duplicate_invalid_and_missing_samples_do_not_fill_support() -> None:
    start = datetime(2010, 1, 1, tzinfo=UTC)
    rows = [
        {
            "timestamp_utc": (start + timedelta(minutes=minute)).isoformat(),
            "numeric_value": value,
            "value_state": "finite_numeric" if value else "blank",
        }
        for minute, value in [(0, "1"), (1, "2"), (1, "2"), (3, "3"), (2, ""), (6, "8")]
    ]
    rows.append({"timestamp_utc": "unknown", "numeric_value": "1", "value_state": "finite_numeric"})
    result = screen.record_qc(rows, start, start + timedelta(minutes=6), 60)
    assert result["expected_bins"] == 6
    assert result["usable_bins"] == 2
    assert result["missing_or_unusable_bins"] == 4
    assert result["empty_timestamp_bins"] == 2
    assert result["duplicate_timestamp_rows"] == 2
    assert result["duplicate_timestamp_excess"] == 1
    assert result["out_of_order_steps"] == 1
    assert result["outside_window_rows"] == 1
    assert result["invalid_timestamp_rows"] == 1
    assert result["longest_supported_minutes"] == 1
    assert result["longest_unsupported_minutes"] == 2
    assert result["max_usable_delta_seconds"] == 180


def test_separate_days_must_not_inherit_group_coverage() -> None:
    start = datetime(2011, 1, 1, tzinfo=UTC)
    end = start + timedelta(minutes=60)
    rows = [
        dict(
            timestamp_utc=(start + timedelta(minutes=i)).isoformat(),
            numeric_value="0.1",
            value_state="finite_numeric",
        )
        for i in range(60)
    ]
    group = screen.record_qc(rows, start, end, 60)
    exported = screen.record_qc(rows[:30], start, end, 60)
    assert group["viewer_support_pass"] and not exported["viewer_support_pass"]
    assert group["coverage_fraction"] == 1 and exported["coverage_fraction"] == 0.5
