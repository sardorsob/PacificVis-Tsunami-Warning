"""Check the local binary contract without using the exporter's decoder."""

import csv
import json
import struct

import numpy as np
import pytest

from scripts.story.audit_grid_gaps import PILOT_EVENT
from scripts.story.export_grid_pairs import Sample, encode, screen
from scripts.story.retain_travel import STORY, cohort, digest


def test_reviewed_pairs_cover_exactly_the_retained_sources() -> None:
    """Catch omitted events, swapped sources, stale receipts and lost exclusions."""
    root = STORY / "grid-sensitivity-v1"
    events = cohort()
    indexes = {path.parent.name: path for path in root.glob("*/index.json")}
    assert set(indexes) == set(events) - {PILOT_EVENT}
    indexes[PILOT_EVENT] = root / "index.json"
    fields = STORY / "travel-time-v1/fields.csv"
    with fields.open(encoding="utf-8") as stream:
        native = {(r["event_id"], r["grid"]): r for r in csv.DictReader(stream)}
    payloads: set[str] = set()
    for event_id, path in indexes.items():
        index = json.loads(path.read_text(encoding="utf-8"))
        event = events[event_id]
        assert index["cohort"] == sorted(events)
        assert index["event"] == {
            "id": event_id,
            "origin_utc": event["origin_utc"],
            "latitude": float(event["latitude"]),
            "longitude": float(event["longitude"]),
        }
        assert index["field_receipts_sha256"] == digest(fields)
        coverage = path.with_name("coverage.csv")
        assert index["coverage"]["sha256"] == digest(coverage)
        with coverage.open(encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        assert sorted(r["pair"] for r in rows) == sorted(index["pairs"]) == ["product", "scale"]
        for row in rows:
            pair = row["pair"]
            meta = index["pairs"][pair]
            assert row["event_id"] == event_id
            assert meta["file"] == f"{event_id}.{pair}.bin"
            assert meta["a_field"]["seconds_sha256"] == native[event_id, "etopo"]["seconds_sha256"]
            if pair == "product":
                assert (
                    meta["b_field"]["seconds_sha256"] == native[event_id, "gebco"]["seconds_sha256"]
                )
                assert int(row["display_valid"]) == index["d034"]["both_by_30h"]
            counts = meta["state_counts"]
            assert sum(counts.values()) == int(row["display_total"]) == 1720 * 850
            assert all(int(row[f"display_{key}"]) == count for key, count in counts.items())
            assert counts["valid"] == int(row["shown_60m_post_d034"]) > 0
            payloads.add(meta["sha256"])
    assert len(payloads) == 2 * len(events)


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
