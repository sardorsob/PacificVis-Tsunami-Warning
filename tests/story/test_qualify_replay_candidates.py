from datetime import UTC, datetime, timedelta

import pytest

from scripts.story.qualify_replay_candidates import coastal_support, offshore_totals


def test_coastal_support_excludes_duplicate_unverified_and_off_grid_rows() -> None:
    start = datetime(2018, 1, 23, 3, 31, 40, tzinfo=UTC)
    stop = start + timedelta(hours=36)

    def point(t: str, q: str = "v", f: str = "0,0,0,0", v: str = "0") -> dict[str, str]:
        return {"t": t, "q": q, "f": f, "v": v}

    result = coastal_support(
        [
            point("2018-01-23 03:30"),
            point("2018-01-23 03:35"),
            point("2018-01-23 03:36"),
            point("2018-01-23 03:42"),
            point("2018-01-23 03:48"),
            point("2018-01-23 03:48", q="p"),
            point("2018-01-23 03:54", f="0,1,0,0"),
            point("2018-01-23 04:00", q="p"),
            point("2018-01-23 04:06", v="NaN"),
            point("2018-01-24 15:36"),
        ],
        start,
        stop,
    )
    assert result["expected_slots"] == 360
    assert result["finite_unique_slots"] == 4
    assert result["clear_verified_slots"] == 2
    assert result["first_clear_utc"] == "2018-01-23T03:36:00+00:00"
    assert result["longest_clear_run_slots"] == 2
    assert result["duplicate_slots"] == 1
    assert result["off_grid_rows"] == 1
    assert result["outside_rows"] == 2
    assert result["candidate_support"] is False


def test_offshore_counts_distinct_file_windows_and_never_counts_bridge_as_qualification() -> None:
    baselines = [
        {
            "event_id": "one",
            "station_year_filename": "46409t2018.txt.gz",
            "usable_unambiguous_timestamps": "100",
            "event_file_candidate_count": "2",
            "canonical_event_file_row": "True",
            "usable_leading_s": "100",
            "usable_trailing_s": "100",
            "usable_max_interior_s": "900",
            "overlapping_event_ids": "two",
        },
        {
            "event_id": "one",
            "station_year_filename": "46409t2018.txt.gz",
            "usable_unambiguous_timestamps": "100",
            "event_file_candidate_count": "2",
            "canonical_event_file_row": "False",
        },
    ]
    extra = [
        {
            "event_id": "one",
            "station_year_filename": "46408t2018.txt.gz",
            "usable_unambiguous_timestamps": "1",
            "usable_leading_s": "50000",
            "usable_trailing_s": "70000",
            "usable_max_interior_s": "",
        }
    ]
    result = offshore_totals(
        {"one": {"label": "Example", "origin_utc": "2018-01-01T00:00:00Z"}}, baselines, extra
    )
    assert result[0]["numeric_window_count"] == 2
    assert result[0]["numeric_at_most_900s_spacing_count"] == 1
    assert result[0]["strict_numeric_overlapping_count"] == 1
    assert result[0]["strict_numeric_multiple_deployment_candidates_count"] == 1
    assert result[0]["replay_qualified"] == 0


def test_offshore_rejects_duplicate_event_file_even_across_searches() -> None:
    row = {
        "event_id": "one",
        "station_year_filename": "46409t2018.txt.gz",
        "usable_unambiguous_timestamps": "0",
        "canonical_event_file_row": "True",
    }
    with pytest.raises(ValueError, match="Duplicate offshore"):
        offshore_totals({"one": {}}, [row], [row])
