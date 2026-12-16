"""Test bulletin clocks without manufacturing minutes or day rollovers."""

from datetime import UTC, datetime

from scripts.story.screen_jma_bulletin import arrival, coordinate, origin


def test_fixed_width_and_negative_zero() -> None:
    assert coordinate(b"- 02484") == -24.84 / 60
    assert origin(b"A1998050408301863") == datetime(1998, 5, 3, 23, 30, 18, 630000, tzinfo=UTC)
    assert origin(b"A199807171749132 ") == datetime(1998, 7, 17, 8, 49, 13, 200000, tzinfo=UTC)


def test_only_complete_observed_times_get_utc() -> None:
    t = datetime(2003, 9, 30, 14, 0, tzinfo=UTC)
    assert arrival(t, b"0100  ") == ("hour", None)
    assert arrival(t, b"01    ") == ("day", None)
    assert arrival(t, b"      ") == ("blank", None)
    assert arrival(t, b"010130") == ("minute", datetime(2003, 9, 30, 16, 30, tzinfo=UTC))
    assert arrival(t, b"291300") == ("date_conflict", None)
