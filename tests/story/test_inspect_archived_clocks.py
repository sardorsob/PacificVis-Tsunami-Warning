"""Clock hypotheses must not become data corrections."""

from datetime import UTC, datetime

import pytest

from scripts.story.inspect_archived_clocks import dual_clock, inspect_candidate, nearest


def test_nearest_never_counts_a_repeated_timestamp_twice() -> None:
    stamp = datetime(2003, 9, 26)
    assert nearest([(stamp, 1), (stamp, 2)]) == {}
    assert nearest([(stamp, 1), (stamp, 1)]) == {stamp: 1}
    assert nearest([(stamp, 99999.99), (stamp, -99999.99)]) == {}
    assert nearest([(stamp, -99999.99)]) == {}


def test_readable_epoch_still_does_not_establish_units_or_zone() -> None:
    evidence = inspect_candidate("adak174-01.dat", ["+00135.25 449997121872"], True)
    assert evidence["hypothesis_first"] == "2001-06-23T00:00:18.720000"
    assert evidence["disposition"] == "hold_missing_convention_zone_units"
    fraction = inspect_candidate(
        "porf269-03.dat", ["268.958344 1.535000", "268.958344 1.535000"], False
    )
    assert fraction["nonincreasing_steps"] == 1
    assert fraction["disposition"] == evidence["disposition"]


def test_dual_clock_does_not_silently_accept_disagreement() -> None:
    assert dual_clock("1397433600 0.589000 201404140000") == datetime(2014, 4, 14, tzinfo=UTC)
    with pytest.raises(ValueError, match="disagree"):
        dual_clock("1397433600 0.589000 201404130000")
