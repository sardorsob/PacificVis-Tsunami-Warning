"""Matched six-minute comparison contracts, independent of retained local arrays."""

import csv
import json
from pathlib import Path
from statistics import median

import numpy as np
import pytest

from scripts.story import build_grid_bathymetry as bathy
from scripts.story.export_grid_pairs import COAST, HORIZON, RECORD, SPREAD, VALID, Sample
from scripts.story.grid_scenarios import Case, CatalogEvent
from scripts.story.retain_travel import STORY, cohort, digest


def test_native_and_selected_spreads_are_independent() -> None:
    """Withhold either raw excess. Only selected grids have the 30-hour limit."""
    depth = np.full(7, 100.0)
    state = np.full(7, VALID, dtype=np.uint8)
    a = Sample(np.array([100.0, 100.0, 108000.0, 108000.0, 108000.01, 100.0, 100.0]), depth, state)
    b = Sample(
        np.array([100.0, 3700.01, 108000.0, 108000.0, 108000.0, 100.0, 100.0]), depth + 50, state
    )
    native = Sample(
        np.array([3700.01, 3700.0, 111600.0, 111600.01, 108000.0, 100.0, 3700.0]),
        np.full(7, np.nan),
        np.array([VALID, VALID, VALID, VALID, VALID, COAST, VALID], dtype=np.uint8),
    )
    payload, stats = bathy.pair(a, b, native, np.zeros(7, dtype=bool))
    records = np.frombuffer(payload, dtype=RECORD)
    assert records["state"].tolist() == [SPREAD, SPREAD, VALID, SPREAD, HORIZON, COAST, VALID]
    assert records["a_depth_m"].tolist() == [0, 0, 100, 0, 0, 0, 100]
    assert records["b_depth_m"].tolist() == [0, 0, 150, 0, 0, 0, 150]
    assert stats["display_valid"] == stats["shown_60m_post_d034"] == 2


def test_native_and_selected_offsets_are_not_added() -> None:
    state = np.zeros(1, dtype=np.uint8)
    a = Sample(np.array([7199.5]), np.array([1000.0]), state)
    b = Sample(np.array([3600.0]), np.array([2000.0]), state)
    native = Sample(np.array([0.0]), np.array([np.nan]), state)
    payload, _ = bathy.pair(a, b, native, np.zeros(1, dtype=bool))
    row = np.frombuffer(payload, dtype=RECORD)[0]
    assert (row["state"], row["a_seconds"], row["b_seconds"]) == (VALID, 7200, 3600)


def test_reject_wrong_hash_or_source_before_sampling(tmp_path: Path) -> None:
    path = tmp_path / "scale.npy"
    np.save(path, np.array([[0.0, 60.0], [120.0, 180.0]]))
    wet = np.ones((2, 2), dtype=bool)
    with pytest.raises(ValueError, match="SHA-256"):
        bathy.read_field((path, "0" * 64, 4), wet, (0, 0))
    with pytest.raises(ValueError, match="Invalid source"):
        bathy.read_field((path, digest(path), 4), wet, (1, 0))


def test_reviewed_cohort_and_offline_matched_support() -> None:
    path = bathy.SUMMARY / "index.json"
    index = json.loads(path.read_text(encoding="utf-8"))
    assert path.stat().st_size < 128 * 1024
    prior = json.loads((STORY / "grid-scenarios-v1/index.json").read_text(encoding="utf-8"))
    expected = {event["id"] for event in prior["events"] if "scale" in event["pairs"]}
    expected.update(cohort())
    assert [entry["id"] for entry in index["events"]] == sorted(expected)
    coverage = bathy.SUMMARY / "coverage.csv"
    assert digest(coverage) == index["coverage"]["sha256"]
    with coverage.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [row["event_id"] for row in rows] == sorted(expected)
    assert len(rows) == 37
    assert {int(row["both_finite_count"]) for row in rows} == {42093}
    assert median(float(row["absolute_mean_min"]) for row in rows) == pytest.approx(2.69636494114)
    for event, row in zip(index["events"], rows, strict=True):
        assert event["pairs"].keys() == {"bathymetry"}
        pair = event["pairs"]["bathymetry"]
        assert pair["file"] == f"{row['event_id']}.bathymetry.bin"
        assert pair["byte_length"] == 1720 * 850 * 14
        assert sum(pair["state_counts"].values()) == 1720 * 850
        assert pair["state_counts"]["valid"] == int(row["display_valid"]) > 0
        assert int(row["shown_60m_post_d034"]) == int(row["display_valid"])


def stub_inputs(monkeypatch: pytest.MonkeyPatch) -> None:
    def blank() -> tuple[dict[str, Case], bathy.Inputs]:
        cases = {
            eid: Case(
                CatalogEvent(
                    event_id=eid,
                    origin_time_utc="2000-01-01T00:00:00Z",
                    longitude=1.0,
                    latitude=2.0,
                    layers=None,
                ),
                "fixture",
                {},
            )
            for eid in ("first", "second")
        }
        return cases, {}

    monkeypatch.setattr(bathy, "inputs", blank)


def test_fresh_replay_uses_separate_tree_and_cleans_failed_exports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bathy, "LEGACY_ROOT", tmp_path)
    stub_inputs(monkeypatch)
    output = tmp_path / "replay"

    def interrupted(staging: Path, cases: dict[str, Case], fields: bathy.Inputs) -> None:
        (staging / "partial.bin").write_bytes(b"unfinished")
        raise ValueError("interrupted")

    monkeypatch.setattr(bathy, "export", interrupted)
    with pytest.raises(ValueError, match="interrupted"):
        bathy.build(output)
    assert not any(path.is_file() for path in output.rglob("*"))

    summary = output / bathy.SUMMARY.relative_to(bathy.ROOT)
    summary.mkdir(parents=True)
    existing = summary / "index.json"
    existing.write_bytes(b"previous receipt")
    with pytest.raises(ValueError, match="fresh bathymetry"):
        bathy.build(output)
    assert existing.read_bytes() == b"previous receipt"


@pytest.mark.parametrize("replacement", [False, True])
def test_second_link_failure_rolls_back_only_this_export(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, replacement: bool
) -> None:
    monkeypatch.setattr(bathy, "LEGACY_ROOT", tmp_path)
    stub_inputs(monkeypatch)
    output = tmp_path / "replay"
    linked: list[Path] = []
    hardlink = Path.hardlink_to

    def stage(staging: Path, cases: dict[str, Case], fields: bathy.Inputs) -> None:
        for eid in cases:
            (staging / f"{eid}.bathymetry.bin").write_bytes(b"payload")

    def fail_second(path: Path, source: Path) -> None:
        if linked:
            if replacement:
                linked[0].unlink()
                linked[0].write_bytes(b"external replacement")
            raise FileExistsError("second link")
        hardlink(path, source)
        linked.append(path)

    monkeypatch.setattr(bathy, "export", stage)
    monkeypatch.setattr(Path, "hardlink_to", fail_second)
    with pytest.raises(FileExistsError, match="second link"):
        bathy.build(output)
    assert len(linked) == 1
    if replacement:
        assert linked[0].read_bytes() == b"external replacement"
    else:
        assert not linked[0].exists()
    assert not (output / bathy.SUMMARY.relative_to(bathy.ROOT) / "index.json").exists()
