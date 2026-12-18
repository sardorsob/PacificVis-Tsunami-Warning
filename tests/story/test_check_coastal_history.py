"""Synthetic chronology and candidate checks for the coastal roster."""

from datetime import date

import pytest

from scripts.story import check_coastal_history as history


def test_station_dates_are_not_instrument_deployment_dates() -> None:
    facts = history.date_evidence(
        {"established": "January 2004", "installDate": "2010-06-02", "removed": ""},
        date(2009, 6, 1),
    )
    assert facts["established"] == {"raw": "January 2004", "relation": "before_event"}
    assert facts["installDate"] == {"raw": "2010-06-02", "relation": "after_event"}
    assert facts["removed"] == {"raw": "", "relation": "not_supplied"}


def test_ambiguous_aliases_are_not_picked_even_if_one_is_nearer() -> None:
    place = {"label": "Harbor, AK", "latitude": 57.0, "longitude": -152.0}
    stations = [
        dict(id="9000001", name="HARBOR, ALASKA", lat=57.0, lng=-152.0),
        dict(id="9000002", name="Harbor, Alternate", lat=57.001, lng=-152.0),
        dict(id="9000003", name="Harbor, Far", lat=57.2, lng=-152.0),
        dict(id="9000004", name="Other", lat=57.0, lng=-152.0),
    ]
    candidates, selected = history.alias_candidates(place, stations)
    assert selected is None
    assert [r["station_id"] for r in candidates] == ["9000001", "9000002", "9000003"]
    assert [r["within_1km"] for r in candidates] == [True, True, False]


def test_native_link_requires_the_exact_ordinal_label_and_position() -> None:
    report = dict(
        report_id="development:2",
        source_id="development",
        source_sha256="test",
        place_text="Harbor, AK",
        source_flags=[],
    )
    place = dict(longitude=-152.0, latitude=57.0)
    before = dict(locationName="Harbor, AK", id=111, tsunamiEventId=5, **place)
    native = before | {"id": 123}
    assert history.native_report(report, [before, native], place)["native_report_id"] == 123
    with pytest.raises(ValueError, match="label/position disagrees"):
        history.native_report(report, [before, native | {"latitude": 57.01}], place)
