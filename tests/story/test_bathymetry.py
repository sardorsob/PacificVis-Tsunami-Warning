"""Analytic and topology controls for the experimental bathymetry solver."""

import math
from pathlib import Path

import numpy as np
import pytest

from analysis.story.bathymetry import (
    BathymetryGrid,
    build_graph,
    haversine_m,
    load_bathymetry,
    source_cell,
    travel_time_seconds,
)

STEP_M = 6_371_000 * math.pi / 180
SPEED = math.sqrt(9.81 * 4_000)


def test_finer_snapshot_requires_exact_six_minute_grid(tmp_path: Path) -> None:
    cache = tmp_path / "data/raw/gebco"
    cache.mkdir(parents=True)
    (cache / "earth_gebco_06m_p.grd").write_bytes(b"not the pinned grid")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        load_bathymetry(tmp_path, 6)


def grid_with_depth(elevation_m: float) -> BathymetryGrid:
    """One-degree cell centers, with an equatorial row and cyclic longitude."""
    return BathymetryGrid(
        lon=np.arange(-180, 180, dtype=float),
        lat=np.arange(-2, 3, dtype=float),
        elevation_m=np.full((5, 360), elevation_m, dtype=np.float64),
    )


def test_constant_depth_equatorial_and_dateline() -> None:
    grid = grid_with_depth(-4_000)
    graph = build_graph(grid)
    times = travel_time_seconds(grid, graph, 179.0, 0.0)
    assert times[2, 359] == 0.0
    assert times[2, 0] == pytest.approx(STEP_M / SPEED)
    assert times[2, 1] == pytest.approx(2 * STEP_M / SPEED)
    assert source_cell(grid, 180.0, 0.0) == source_cell(grid, -180.0, 0.0)


def test_oblique_paths_have_stencil_direction_bias() -> None:
    grid = grid_with_depth(-4_000)
    times = travel_time_seconds(grid, build_graph(grid), 0.0, 0.0)
    direct = float(haversine_m(0.0, 0.0, 2.0, 1.0)) / SPEED
    assert 1.07 < times[3, 182] / direct < 1.09


def test_variable_depth_uses_mean_slowness_on_same_wet_mask() -> None:
    grid = grid_with_depth(0)
    grid.elevation_m[2, 180:182] = [-1_000, -4_000]
    variable = travel_time_seconds(grid, build_graph(grid), 0.0, 0.0)
    control = travel_time_seconds(grid, build_graph(grid, constant_depth_m=4_000), 0.0, 0.0)
    assert variable[2, 181] == pytest.approx(1.5 * STEP_M / SPEED)
    assert control[2, 181] == pytest.approx(STEP_M / SPEED)
    assert np.isinf(control[2, 182])


def test_corner_touching_and_missing_cells_are_barriers() -> None:
    grid = grid_with_depth(0)
    grid.elevation_m[2, 180] = -4_000
    grid.elevation_m[3, 181] = -4_000
    grid.elevation_m[2, 181] = np.nan
    graph = build_graph(grid)
    times = travel_time_seconds(grid, graph, 0.0, 0.0)
    assert np.count_nonzero(np.isfinite(times)) == 1
    with pytest.raises(ValueError, match="dry or NoData"):
        travel_time_seconds(grid, graph, 1.0, 0.0)
    with pytest.raises(ValueError, match="dry or NoData"):
        travel_time_seconds(grid, graph, 0.0, 1.0)
