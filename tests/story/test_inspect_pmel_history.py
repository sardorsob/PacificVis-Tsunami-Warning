"""Archive time support, not tsunami onset."""

from datetime import UTC, datetime

import pytest

from scripts.story.inspect_pmel_history import anchored, packed


def test_date_anchor_ends_at_a_new_hour() -> None:
    times, bad, undated = anchored([b"0 0 0.1 11/26/1999", b"0 1 0.2", b"0 x 0.3", b"1 0 0.4"])
    assert times == [datetime(1999, 11, 26, 0, i, tzinfo=UTC) for i in (0, 1)]
    assert (bad, undated) == (1, 1)


def test_packed_data_check_declared_count_and_sentinel() -> None:
    lines = [
        b"example dt= 60s  n= 2",
        b"TSTART=198.000000 days = 1998/07/17 00:00:00 UTC [m]=data/1000",
        b"estimated",
        b"missing value flag = -9999999",
        b"",
        b"42 -9999999",
    ]
    assert packed(lines)[0] == [datetime(1998, 7, 17, tzinfo=UTC)]
    with pytest.raises(ValueError, match="count"):
        packed(lines + [b"1"])
