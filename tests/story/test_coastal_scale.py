"""Checks for the isolated coastal-grid research run."""

from pathlib import Path

import numpy as np
import pytest

from analysis.story.bathymetry import BathymetryGrid, source_cell
from analysis.story.grid_scale import DRY, MISSING, MIXED, WET
from scripts.story.coastal_scale import coarsen_four, describe_block, measure, run


def test_block_middle_spherical_weight_and_missing_precedence() -> None:
    """Two native centers bound the coarse center; land and NoData stay separate."""
    z = np.array(
        [
            [-100.0, -200.0, 0.0, 1.0, 0.0, np.nan, -10.0, 0.0],
            [-300.0, -400.0, 2.0, 3.0, -10.0, -11.0, -12.0, -13.0],
            [-123.0, -123.0, -1.0, -1.0, -1.0, -1.0, -1.0, -1.0],
            [-123.0, -123.0, -1.0, -1.0, -1.0, -1.0, -1.0, -1.0],
        ],
        dtype=np.float64,
    )
    native = BathymetryGrid(np.arange(8, dtype=np.float64) + 0.5, np.arange(80.0, 84.0) + 0.5, z)
    coarse, states = coarsen_four(native)
    assert coarse.lon.tolist() == [1.0, 3.0, 5.0, 7.0]
    assert coarse.lat.tolist() == [81.0, 83.0]
    assert states.tolist() == [[WET, DRY, MISSING, MIXED], [WET, WET, WET, WET]]
    assert np.isnan(coarse.elevation_m[0, 1:]).all()
    weights = np.diff(np.sin(np.deg2rad([80.0, 81.0, 82.0])))
    expected = np.average([-150.0, -350.0], weights=weights)
    assert coarse.elevation_m[0, 0] == pytest.approx(expected)
    assert expected != -250.0
    assert coarse.elevation_m[1, 0] == -123.0
    assert describe_block(native, (1, 4), 2) == {
        "row": 0,
        "col": 2,
        "wet_native_cells": 2,
        "native_cell_count": 4,
        "state": "missing",
        "native_elevations_m_south_first": [[0.0, None], [-10.0, -11.0]],
    }


def test_coarse_source_uses_containing_block_across_longitude_seam() -> None:
    """Actual centers retain the native nesting and longitude equivalence."""
    lon = np.arange(-157.5, 180.0, 45.0)
    lat = np.array([-67.5, -22.5, 22.5, 67.5])
    native = BathymetryGrid(lon, lat, np.full((4, 8), -110.0))
    coarse, _ = coarsen_four(native)
    assert coarse.lon.tolist() == [-135.0, -45.0, 45.0, 135.0]
    for x, expected in [(-179.99, 0), (179.99, 3), (180.01, 0), (-180.01, 3)]:
        row, col = source_cell(native, x, 0.01)
        assert source_cell(coarse, x, 0.01) == (row // 2, col // 2) == (1, expected)


@pytest.mark.parametrize(
    ("lon", "lat", "shape", "message"),
    [
        ([0.0, 1.0, 2.0], [-1.0, 0.0], (2, 3), "even"),
        ([0.0, 1.0, 2.0, 4.0], [-1.0, 0.0], (2, 4), "regular ascending"),
        ([1.0, 0.0], [-1.0, 0.0], (2, 2), "regular ascending"),
        ([0.0, 1.0], [-1.0, 0.0], (2, 1), "shape"),
        ([0.0, 1.0], [89.0, 90.0], (2, 2), "pole"),
    ],
)
def test_coarsen_rejects_unregistered_inputs(
    lon: list[float], lat: list[float], shape: tuple[int, int], message: str
) -> None:
    """Invalid registration fails before aggregation."""
    with pytest.raises(ValueError, match=message):
        coarsen_four(BathymetryGrid(np.array(lon), np.array(lat), np.zeros(shape)))


def test_field_reachability_wraps_longitude_but_not_latitude(tmp_path: Path) -> None:
    """The only reachable neighbor wraps east/west; separated wet probes stay infinite."""
    lon = np.arange(-150.0, 180.0, 60.0)
    lat = np.array([-67.5, -22.5, 22.5, 67.5])
    z = np.zeros((4, 6))
    z[0, 0] = z[0, -1] = z[-1, 0] = -1000.0
    z[0, 1] = np.nan
    path = tmp_path / "periodic.npy"
    samples, info = measure(
        BathymetryGrid(lon, lat, z),
        (0, 0),
        path,
        lon[[0, -1, 0, 1]],
        lat[[0, 0, -1, 0]],
        np.array([1.0, 2.0, 3.0, 4.0]),
    )
    assert samples[0] == 0
    assert 0 < samples[1] < np.inf
    assert np.isposinf(samples[2:]).all()
    assert info["wet_cells"] == 3
    assert info["reachable_cells"] == 2
    assert info["probes"] == {
        "wet_count": 3,
        "wet_area_km2": 6.0,
        "dry_count": 0,
        "dry_area_km2": 0.0,
        "mixed_count": 0,
        "mixed_area_km2": 0.0,
        "missing_count": 1,
        "missing_area_km2": 4.0,
        "reachable_count": 2,
        "reachable_area_km2": 3.0,
        "wet_disconnected_count": 1,
        "wet_disconnected_area_km2": 3.0,
    }
    field = np.load(path, allow_pickle=False)
    assert np.isfinite(field).sum() == 2


def test_run_rejects_destinations_outside_coastal_output_roots(tmp_path: Path) -> None:
    """The CLI cannot write to pre-existing grid-scenario or arbitrary outputs."""
    out = tmp_path / "field"
    with pytest.raises(ValueError, match="fresh destinations"):
        run(tmp_path, out, tmp_path / "report")
    assert not out.exists()
