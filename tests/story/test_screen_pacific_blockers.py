"""Keep independent evidence streams separate in the event queue."""

import pytest

from scripts.story.screen_pacific_blockers import aligned, blockers, reconcile


def test_no_partial_or_ambiguous_join() -> None:
    event = {"event_id": "x", "origin_utc": "date", "label": "location"}
    assert aligned([event], [event]) == {"x": event}
    for rows in ([], [event, event], [dict(event, event_id="y")], [dict(event, origin_utc="b")]):
        with pytest.raises(ValueError):
            aligned([event], rows)


def test_independent_holds_survive_station_and_model_success() -> None:
    event = {
        "event_id": "usb000sk6k",
        "component_scope": "single_source_metadata",
        "static_map_url": "image.jpg",
    }
    recovery = {
        "app_stations": "3",
        "prior_source_ids": "8",
        "display_eligible_sites": "3",
        "other_series_codes_not_verified_sites": "",
        "unparsed": "1",
        "provider_unavailable": "0",
        "missing_download": "0",
    }
    flags = blockers(event, recovery, "complete")
    assert {"printed_date", "native_geometry", "unparsed"} <= set(flags)
    assert "no_viewer_records" not in flags
    with pytest.raises(ValueError):
        blockers(dict(event, component_scope="compound_unresolved"), recovery, "complete")
    with pytest.raises(ValueError):
        blockers(event, recovery, "running")


def test_reconciles_frozen_results_without_cross_event_promotion() -> None:
    rows = reconcile()
    assert len(rows) == len({row["event_id"] for row in rows}) == 41
    assert sum(int(row["display_metric_mismatches"]) for row in rows) == 7
    assert sum(row["model_status"] == "complete" for row in rows) == 33
    assert all("native_geometry" in row["blockers"] for row in rows)
    same_day = {row["event_id"] for row in rows if "shared_origin_day" in row["blockers"]}
    assert same_day == {"usp000d3ka", "usp000d3mb"}
