"""Check the local binary contract without using the exporter's decoder."""

import struct

import numpy as np
import pytest

from scripts.story.export_grid_pairs import Sample, encode, screen


def test_raw_flags_precede_integer_rounding() -> None:
    a = np.full(9, 600.0)
    b = a + [0, 0.01, -0.01, 299.99, 300, 900, 1800, 3600, 3600.01]
    state = np.array([0] * 8 + [7], dtype=np.uint8)
    data = encode(a, b, np.full(9, 80.5), np.full(9, 81.5), state).tobytes()
    assert len(data) == 9 * 14
    rows = list(struct.iter_unpack("<IIHHBB", data))
    assert rows[0] == (600, 600, 80, 82, 0, 0)
    assert rows[1] == (600, 601, 80, 82, 0, 24)
    assert rows[2] == (600, 600, 80, 82, 0, 20)
    assert rows[3] == (600, 900, 80, 82, 0, 8)
    assert [r[-1] for r in rows[4:8]] == [9, 10, 11, 11]
    assert rows[8] == (0, 0, 0, 0, 7, 0)


def test_scale_does_not_inherit_gebco_horizon() -> None:
    def sample(times: list[float], states: list[int]) -> Sample:
        return Sample(np.array(times), np.full(len(times), 1.0), np.array(states, dtype=np.uint8))

    a = sample([107999.0, 107999.0, 1000.0, 1000.0], [0, 0, 0, 0])
    gebco = sample([108001.0, 107999.0, 5000.0, np.nan], [0, 0, 0, 5])
    coarse = sample([108000.0, 108001.0, 1000.0, 1000.0], [0, 0, 0, 0])
    state, counts = screen(a, coarse, gebco, np.zeros(4, dtype=bool))
    assert state.tolist() == [0, 6, 7, 5]
    assert counts["shown_60m_pre_d034"] == 3
    assert counts["shown_60m_post_d034"] == 1


@pytest.mark.parametrize("state", range(1, 8))
def test_withheld_record_contains_no_numeric_data(state: int) -> None:
    missing = np.array([np.nan])
    raw = encode(missing, missing, missing, missing, np.array([state], dtype=np.uint8))
    assert raw.tobytes() == bytes(12) + bytes((state, 0))
