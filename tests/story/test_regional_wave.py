"""Coverage cannot silently promote a regional wave to a standard travel-time pair."""

import csv
import json
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

from scripts.story.regional_export import VARIANTS, frame, margin, pacific, probes
from scripts.story.regional_review import PIN, verify
from scripts.story.regional_wave import BASE, CASES, IDS, OUT
from scripts.story.sift_wave import check_pin


def test_local_families() -> None:
    with (OUT / "events.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == len({r["event_id"] for r in rows}) == 49
    assert all(r["interactive"] == "true" and r["release"] == "withheld" for r in rows)
    assert sum(int(r["standard_count"]) for r in rows) == 154
    assert Counter(r["comparison"] for r in rows) == dict(
        standard=40, component=2, point=4, regional_wave=3
    )
    assert {r["event_id"] for r in rows if r["comparison"] == "regional_wave"} == set(IDS.values())


@pytest.mark.parametrize("case", list(CASES))
def test_common_controls(case: str) -> None:
    check_pin(OUT / "index.json", PIN)
    entry = json.loads((OUT / "index.json").read_bytes())[IDS[case]]
    pins = json.loads((OUT / "audit.json").read_bytes())["models"]
    bounds, view, duration, extra = CASES[case]
    assert margin(bounds, view) == entry["boundary_km"] > entry["speed_screen_km"]
    assert {"haida": 20416, "tocopilla": 7466, "hojancha": 6482}[case] == entry["valid"] < entry[
        "cells"
    ] and entry["minutes"] == duration
    reference = probes(case, "baseline")
    assert len(reference) == 3 + len(extra)
    for v in VARIANTS:
        for suffix in ("json", "csv"):
            p = OUT / f"{case}-{v}.{suffix}"
            check_pin(p, pins[p.name])
        other = probes(case, v)
        assert other.keys() == reference.keys()
        for name, a in reference.items():
            assert (
                np.max(np.abs(a - other[name]))
                == entry["probe_max_abs_gap_from_baseline_m"][name][v]
            )


def test_patch_order_ghosts_and_coordinates(tmp_path: Path) -> None:
    t = tmp_path / "fort.t0001"
    t.write_text("300\n4\n2\n3\n2\n2\nbinary64\n")
    q = tmp_path / "fort.q0001"
    chunks: list[bytes] = []
    with q.open("w") as f:
        for i, x in enumerate((1, 0)):
            f.write(f"{i + 1}\n1\n15\n15\n{x}\n0\n{1 / 15}\n{1 / 15}\n")
            patch = np.full((19, 19, 4), -999.0, dtype="<f8")
            patch[2:-2, 2:-2, 0] = 500.0
            patch[2:-2, 2:-2, 3] = np.arange(15)[:, None] * 30 + np.arange(15)[None, :] + x * 15
            chunks.append(patch.tobytes())
    (tmp_path / "fort.b0001").write_bytes(b"".join(chunks))
    values = frame(tmp_path, 1, (0, 2, 0, 1))
    np.testing.assert_array_equal(values[:, :, 1], np.arange(450).reshape(15, 30))
    t.write_text(t.read_text().replace("300", "299"))
    with pytest.raises(ValueError):
        frame(tmp_path, 1, (0, 2, 0, 1))


@pytest.mark.skipif(not (BASE / "paired").exists(), reason="Local regional payloads absent")
def test_replay(tmp_path: Path) -> None:
    verify(BASE / "paired", tmp_path)
    for f in ("events.csv", "audit.json"):
        assert (tmp_path / f).read_bytes() == (OUT / f).read_bytes()


def test_pacific_has_no_wrap_or_diagonal_crossing() -> None:
    depth = np.ones((4, 6))
    depth[:2, 2] = depth[2:, 3] = 0
    mask = pacific(depth, (0, 0))
    assert mask[:, :2].all() and not mask[:, 4:].any()
    with pytest.raises(ValueError, match="dry"):
        pacific(depth, (0, 2))
