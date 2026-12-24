"""Contract tests for the local matched-resolution case."""

import numpy as np
import pytest

from analysis.story.bathymetry import BathymetryGrid, FloatArray
from analysis.story.fast_marching import solve
from analysis.story.grid_scale import coarsen, solve_scale


def _grid(elevation: FloatArray) -> BathymetryGrid:
    """A small global pixel grid, with rows ordered south to north."""
    rows, cols = elevation.shape
    return BathymetryGrid(
        -180 + (np.arange(cols, dtype=np.float64) + 0.5) * (360 / cols),
        -90 + (np.arange(rows, dtype=np.float64) + 0.5) * (180 / rows),
        elevation,
    )


def test_all_wet() -> None:
    coarse, state = coarsen(_grid(np.full((6, 9), -100.0)))
    np.testing.assert_array_equal(coarse.lon, [-120.0, 0.0, 120.0])
    np.testing.assert_array_equal(coarse.lat, [-45.0, 45.0])
    np.testing.assert_array_equal(coarse.elevation_m, np.full((2, 3), -100.0))
    np.testing.assert_array_equal(state, np.zeros((2, 3), dtype=np.uint8))


def test_strait() -> None:
    elevation = np.zeros((6, 12), dtype=np.float64)
    elevation[:3, :3] = elevation[:3, 6:9] = -100
    elevation[1, 3:6] = -100
    native = _grid(elevation)
    assert np.isfinite(solve(native, 1, 1, "fmm", periodic=True)[1, 7])
    coarse, state = coarsen(native)
    assert state[0, 1] == 2
    assert np.isnan(coarse.elevation_m[0, 1])
    field = solve_scale(coarse, state, -135, -45, (1, 1))
    assert field is not None
    assert not np.isfinite(field[0, 2])


def test_missing_seed() -> None:
    elevation = np.full((6, 9), -100.0)
    elevation[2, 0] = 0
    elevation[2, 1] = np.nan
    native = _grid(elevation)
    coarse, state = coarsen(native)
    assert state[0, 0] == 3  # Missing wins over a mixed wet/dry block.
    assert np.isnan(coarse.elevation_m[0, 0])
    assert solve_scale(coarse, state, -160, -75, (0, 0)) is None


def test_area_weighting_uses_spherical_strips() -> None:
    elevation = np.full((6, 9), -100.0)
    elevation[0] = -200
    coarse, _ = coarsen(_grid(elevation))
    # The -90° to -60° strip covers about 13.4% of the southern hemisphere.
    assert coarse.elevation_m[0, 0] == pytest.approx(-113.397459621556)


def test_noncentral_source_uses_fixed_cell_and_longitude_wrap_only() -> None:
    elevation = np.zeros((9, 12), dtype=np.float64)
    elevation[:3, :3] = elevation[:3, -3:] = elevation[-3:, :3] = -100
    coarse, state = coarsen(_grid(elevation))
    field = solve_scale(coarse, state, -165, -80, (0, 0))
    assert field is not None
    assert field[0, 0] == 0
    assert np.isfinite(field[0, -1])
    assert not np.isfinite(field[-1, 0])
    assert state[1, 0] == 1
    assert np.isnan(coarse.elevation_m[1, 0])
