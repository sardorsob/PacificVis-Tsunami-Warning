"""Registry leads cannot be promoted by nearest-neighbor matching."""

from scripts.story.expand_pacific_windows import candidate, classify, datum_retry, windows


def test_only_original_valparaiso_errors_retried() -> None:
    keys = datum_retry()
    assert len(keys) == 3 and {s for _, s, _ in keys} == {"9963950"}


def test_do_not_credit_a_reference_as_a_linked_station() -> None:
    assert classify(dict(reference=True, direct_id=False, registry_lead=False)) == "reference_only"
    assert classify(dict(reference=True, direct_id=False, registry_lead=True)) == "registry_only"
    assert classify(dict(reference=True, direct_id=True, registry_lead=True)) == "direct"


def test_registry_requires_exact_label_and_unique_local_station() -> None:
    station = {"id": "1612340", "name": "Honolulu", "lat": 21.303, "lng": -157.864}
    place = {"label": "HONOLULU, OAHU", "latitude": 21.307, "longitude": -157.867}
    assert candidate(place, [station]) == "1612340"
    assert not candidate(place, [station, dict(station, id="1612341")])
    assert not candidate(place, [dict(station, lat=21.5)])
    assert not candidate(place, [dict(station, name="Honolulu Harbor")])


def test_each_event_has_one_explicit_reference() -> None:
    rows = windows({"e": {"origin_utc": "2009-10-01T04:00:00Z"}}, {("e", "1612340")}, set())
    assert len(rows) == 1
    assert rows[0]["reference"] and rows[0]["direct_id"]
    assert not rows[0]["registry_lead"]
