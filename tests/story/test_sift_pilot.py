"""Compressed SIFT records are not arrays of wave heights."""

import json
import struct

import pytest

from scripts.story.sift_pilot import OUT, RAW, requests, run, unpack, window


def test_signed_residuals_across_segments() -> None:
    # Residuals 1000, -1000, 1, -1, -2. Predictor carries across boundaries.
    data = struct.pack("<HBhhHB", 2, 2, 1000, -1000, 3, 0) + bytes([0x17, 0xE8])
    assert unpack(data, 5).tolist() == [1000, 1000, 1001, 1001, 999]
    assert unpack(struct.pack("<HBi", 1, 4, -65770), 2).tolist() == [-65770]


@pytest.mark.parametrize(
    "bad",
    [
        b"",
        b"\x01",
        b"\x01\x00\x01",
        b"\x01\x00\x00\x10",
        b"\x00\x00\x00",
        b"\x02\x00\x01xx",
        b"\x01\x00\x03xxx",
    ],
)
def test_bad_record(bad: bytes) -> None:
    with pytest.raises(ValueError):
        unpack(bad, 1)


def test_signed_combination_precedes_threshold_and_omits_incomplete_records() -> None:
    def flat(n: int, value: int) -> bytes:
        return struct.pack("<HBhh", n, 2, value, -value) + bytes(2 * (n - 2))

    a, b, c, d = (float(i) for i in range(4))
    traces = {
        "x": {(i, a): (0, flat(26, 2000)) for i in [a, b, c, d]},
        "y": {
            (a, a): (0, flat(26, -2000)),
            (b, a): (1, flat(26, 2000)),
            (c, a): (0, flat(25, 2000)),
        },
    }
    stats = window(traces, {"x": 1.0, "y": 1.0})
    assert (stats["common"], stats["complete"]) == (3, 1)
    assert stats["thresholds_cm"]["1"] == dict(below=1, initially=0, later=0)


def test_source_accounting() -> None:
    data = json.loads((OUT / "audit.json").read_text())
    units = [v for k, v in data["units"].items() if k.endswith("-3.nc")]
    assert len(units) == 6
    assert [
        sum(r[k] for r in units)
        for k in ("traces", "missing", "initial_checked", "short_records", "short_nonzero")
    ] == [2775, 2049, 2350, 970, 950]
    assert max(r["max_initial_mismatch_cm"] for r in units) <= 0.000501
    assert len(requests()) == 19
    for item in data["experimental_windows"].values():
        for counts in item["thresholds_cm"].values():
            assert sum(counts.values()) == item["complete"] <= item["common"]


@pytest.mark.skipif(not RAW.exists(), reason="Local NOAA inputs unavailable")
def test_local_replay() -> None:
    assert run() == json.loads((OUT / "audit.json").read_text())
