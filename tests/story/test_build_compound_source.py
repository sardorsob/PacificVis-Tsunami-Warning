"""Preserve compound identity, separate chronology and never relocate a dry point."""

from pathlib import Path

import numpy as np
import pytest

from analysis.story.bathymetry import BathymetryGrid
from analysis.story.grid_scale import coarsen
from scripts.story import build_compound_source as compound


def test_exact_component_chronology_and_attribution() -> None:
    if not compound.FINITE.is_file():
        pytest.skip("G2 manifest is not present")
    try:
        groups = compound.chronology()
    except FileNotFoundError as err:
        if err.filename and Path(err.filename).is_relative_to(compound.ROOT / "data/raw/usgs"):
            pytest.skip("Local USGS snapshots are not present")
        raise
    by_anchor = {group["anchor_event_id"]: group for group in groups}
    assert set(by_anchor) == {"usp0007jcu", "usp000gs2d", "usp000h2g9", "usp000h5np"}
    for anchor, duration in {
        "usp0007jcu": 40880.520,
        "usp000gs2d": 10189.640,
        "usp000h2g9": 936.770,
        "usp000h5np": 2902.770,
    }.items():
        group = by_anchor[anchor]
        assert group["sequence_status"] == "compound_unresolved"
        first, second = group["components"]
        assert first["offset_from_first_component_s"] == 0
        assert second["offset_from_first_component_s"] == duration
        assert (
            first["publication_or_replay_status"]
            == second["publication_or_replay_status"]
            == "held"
        )
    adak, _ = by_anchor["usp0007jcu"]["components"]
    gizo_earlier, gizo = by_anchor["usp000h5np"]["components"]
    assert adak["attribution"]["reported_minus_catalog_origin_s"] == 0.520
    assert gizo["attribution"]["reported_minus_catalog_origin_s"] == 2.360
    assert gizo_earlier["id"] == "usp000h5nd" and not gizo_earlier["component_scenario_authorized"]
    assert {
        e["id"] for g in groups for e in g["components"] if e["component_scenario_authorized"]
    } == compound.SCENARIOS


def test_dry_seed_and_mixed_block_are_recorded_without_relocation() -> None:
    lon = np.arange(-150, 180, 60, dtype=np.float64)
    lat = np.arange(-75, 90, 30, dtype=np.float64)
    depths = np.full((6, 6), -50.0)
    depths[1, 2] = 1
    native = BathymetryGrid(lon, lat, depths)
    coarse, states = coarsen(native)
    gebco = BathymetryGrid(lon, lat, np.full((6, 6), -60.0))
    evidence = compound.eligibility(native, gebco, coarse, states, -30, -45)
    assert (evidence["etopo"]["row"], evidence["etopo"]["col"]) == (1, 2)
    assert evidence["etopo"]["state"] == "dry"
    assert evidence["gebco"]["state"] == evidence["source"]["state"] == "wet"
    assert evidence["scale"]["state"] == "mixed"
    assert not any(cell["eligible_with_etopo_reference"] for cell in evidence.values())
    assert (evidence["source"]["row"], evidence["source"]["col"]) == (2, 2)
    assert (
        compound.eligibility(native, gebco, coarse, states, -30, 75)["source"]["state"] == "outside"
    )


def test_output_guard_rejects_existing_or_outside(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    protected = tmp_path / "runs"
    protected.mkdir()
    monkeypatch.setattr(compound, "LOCAL_ROOT", protected)
    for path in (protected, tmp_path / "elsewhere"):
        with pytest.raises(ValueError, match="new directory"):
            compound.build(tmp_path, path)
