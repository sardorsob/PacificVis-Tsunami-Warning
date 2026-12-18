"""Keep name leads and off-map timing separate in the pinned development census."""

import csv
from collections import Counter
from pathlib import Path

import pytest

from scripts.story import screen_unplaced_reports as screen

ROOT = Path(__file__).resolve().parents[2]
SERVED = ROOT / "app/demo-public/data"


@pytest.fixture
def census() -> list[screen.CensusRow]:
    if not (SERVED / "events.json").is_file():
        pytest.skip("local reviewed event index unavailable")
    return screen.census(SERVED)


def test_unplaced_replay_includes_reports_without_estimates(census: list[screen.CensusRow]) -> None:
    assert len(census) == len({(r["event_id"], r["report_id"]) for r in census}) == 308
    assert len({r["event_id"] for r in census if r["reported_in_window"]}) == 20
    assert sum(r["reported_in_window"] for r in census) == 308
    assert sum(r["paired"] for r in census) == 214
    assert sum(not r["paired"] and r["reported_in_window"] for r in census) == 94
    tohoku = [r for r in census if r["event_id"] == "official20110311054624120_30"]
    assert (sum(r["reported_in_window"] for r in tohoku), sum(r["paired"] for r in tohoku)) == (
        122,
        84,
    )


def test_name_leads_count_coordinates_and_ids_separately(census: list[screen.CensusRow]) -> None:
    assert Counter(r["lead_class"] for r in census if r["paired"]) == {
        "no_exact_name_lead": 96,
        "single_coordinate_lead_only": 105,
        "conflicting_coordinates_no_assignment": 13,
    }
    leads = [
        r
        for r in census
        if r["lead_class"] == "single_coordinate_lead_only" and r["historical_site_ids"] > 1
    ]
    assert len(leads) == 7 and all(r["historical_coordinates"] == 1 for r in leads)
    assert all(
        not {"name", "latitude", "longitude", "site_id", "reported_minutes"} & r.keys()
        for r in census
    )


def test_saved_census_is_the_reproducible_output(census: list[screen.CensusRow]) -> None:
    with (ROOT / screen.OUTPUT).open(encoding="utf-8", newline="") as stream:
        assert list(csv.DictReader(stream)) == [
            {key: str(value) for key, value in row.items()} for row in census
        ]


def test_refuses_arrival_content_that_does_not_match_the_event_pin(tmp_path: Path) -> None:
    if not (SERVED / "events.json").is_file():
        pytest.skip("local reviewed event index unavailable")
    (tmp_path / "events.json").write_bytes((SERVED / "events.json").read_bytes())
    first = tmp_path / "story-arrivals-v2/usp0007jcu.json"
    first.parent.mkdir()
    first.write_bytes(b"{}")
    with pytest.raises(ValueError, match="byte count or SHA-256"):
        screen.census(tmp_path)


def test_refuses_an_unpinned_event_index(tmp_path: Path) -> None:
    (tmp_path / "events.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="byte count or SHA-256"):
        screen.census(tmp_path)
