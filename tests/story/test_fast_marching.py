"""Analytic and graph-parity cases for the implicit wet-grid solvers."""

from typing import Literal

import numpy as np
import pytest

from analysis.story.bathymetry import (
    GRAVITY_M_S2,
    BathymetryGrid,
    build_graph,
    haversine_m,
    travel_time_seconds,
)
from analysis.story.fast_marching import solve, solve_boundary

SPEED = np.sqrt(GRAVITY_M_S2 * 4000)


def regular_grid(step: float, center_lat: float) -> BathymetryGrid:
    """Regional patch with constant depth and centered source."""
    axis = np.linspace(-2.0, 2.0, int(4 / step) + 1)
    return BathymetryGrid(axis, axis + center_lat, np.full((axis.size, axis.size), -4000.0))


@pytest.mark.parametrize("center_lat", [0.0, 65.0])
def test_fmm_spherical_cardinal_and_oblique_refinement(center_lat: float) -> None:
    errors: list[float] = []
    targets = ((1.5, 0.0), (0.0, 1.5), (1.0, 1.5), (-1.5, -1.0))
    for step in (0.5, 0.125):
        grid = regular_grid(step, center_lat)
        center = grid.lat.size // 2
        times = solve(grid, center, center, "fmm", periodic=False)
        expected = np.array(
            [float(haversine_m(0, center_lat, x, center_lat + y)) / SPEED for x, y in targets]
        )
        actual = np.array(
            [times[center + round(y / step), center + round(x / step)] for x, y in targets]
        )
        assert np.max(np.abs(actual / expected - 1)) < 0.20
        errors.append(float(np.linalg.norm(actual - expected)))
    assert errors[1] < 0.7 * errors[0]


@pytest.mark.parametrize("method", ["d8", "fmm"])
def test_seam_and_closed_regional_boundary(method: Literal["d8", "fmm"]) -> None:
    grid = BathymetryGrid(
        np.arange(-180, 180, dtype=float),
        np.arange(-1, 2, dtype=float),
        np.full((3, 360), -4000.0),
    )
    grid.elevation_m[2, :] = 0
    grid.elevation_m[0, :] = 0
    grid.elevation_m[1, 1:-1] = 0
    expected = float(haversine_m(179, 0, -180, 0)) / SPEED
    assert solve(grid, 1, 359, method)[1, 0] == pytest.approx(expected)
    assert np.isinf(solve(grid, 1, 359, method, periodic=False)[1, 0])


@pytest.mark.parametrize("method", ["d8", "fmm"])
def test_latitude_does_not_wrap(method: Literal["d8", "fmm"]) -> None:
    grid = BathymetryGrid(
        np.arange(-135, 180, 90, dtype=float),
        np.arange(-67.5, 90, 45, dtype=float),
        np.full((4, 4), -4000.0),
    )
    grid.elevation_m[1:-1, :] = 0
    assert np.isinf(solve(grid, 0, 0, method)[-1]).all()


@pytest.mark.parametrize("method", ["d8", "fmm"])
def test_dry_source_and_diagonal_only_contact(method: Literal["d8", "fmm"]) -> None:
    grid = regular_grid(1.0, 0.0)
    grid.elevation_m[:] = 0
    grid.elevation_m[1, 1] = -4000
    grid.elevation_m[2, 2] = -4000
    grid.elevation_m[1, 2] = np.nan
    assert np.count_nonzero(np.isfinite(solve(grid, 1, 1, method, periodic=False))) == 1
    with pytest.raises(ValueError, match="dry or NoData"):
        solve(grid, 1, 2, method, periodic=False)


def test_variable_depth_one_dimensional_update() -> None:
    grid = regular_grid(1.0, 0.0)
    grid.elevation_m[:] = 0
    grid.elevation_m[2, 2:] = [-4000, -1000, -4000]
    step_s = float(haversine_m(0, 0, 1, 0)) / SPEED
    assert solve(grid, 2, 2, "fmm", periodic=False)[2, 2:] == pytest.approx(
        [0, 2 * step_s, 3 * step_s]
    )
    assert solve(grid, 2, 2, "d8", periodic=False)[2, 2:] == pytest.approx(
        [0, 1.5 * step_s, 3 * step_s]
    )


def test_d8_matches_sparse_periodic_graph() -> None:
    grid = BathymetryGrid(
        np.arange(-180, 180, dtype=float),
        np.arange(39, 44, dtype=float),
        np.random.default_rng(23).uniform(-5000, 2000, (5, 360)),
    )
    grid.elevation_m[2, -1] = -4000
    grid.elevation_m[2, 0] = -4000
    expected = travel_time_seconds(grid, build_graph(grid), 179, 41)
    actual = solve(grid, 2, 359, "d8")
    np.testing.assert_allclose(actual, expected, rtol=1e-12, atol=1e-10)


def test_boundary_replays_same_grid_crop_with_multiple_faces() -> None:
    grid = regular_grid(0.125, 35.0)
    grid.elevation_m[:, 18:] = -2800
    grid.elevation_m[22:25, 20:23] = 0
    original = solve(grid, 12, 14, "fmm", periodic=False)
    window = np.s_[16:29, 17:30]
    expected = original[window]
    times = np.full_like(expected, np.inf)
    times[[0, -1], :] = expected[[0, -1], :]
    times[:, [0, -1]] = expected[:, [0, -1]]
    assert times[0, 0] < times[-1, -1]
    crop = BathymetryGrid(grid.lon[window[1]], grid.lat[window[0]], grid.elevation_m[window])
    np.testing.assert_array_equal(solve_boundary(crop, times), expected)


def test_boundary_accepts_uneven_fixed_times_in_causal_order() -> None:
    grid = regular_grid(1.0, 0.0)
    step_s = float(haversine_m(0, 0, 1, 0)) / SPEED
    boundary = np.full((5, 5), np.inf)
    boundary[2, 0] = 0
    boundary[3, 0] = 100 * step_s
    steps = solve_boundary(grid, boundary) / step_s
    assert steps[2, 1] == pytest.approx(1)
    assert steps[3, 0] == pytest.approx(100)  # A fixed late seed cannot be improved.
    assert steps[1, 0] == pytest.approx(1)  # An unseeded wet edge remains traversable.
    assert steps[2, 4] == pytest.approx(4)  # No cyclic shortcut between the blank faces.
    assert np.isinf(boundary[2, 4])  # Input remains an immutable boundary condition.


@pytest.mark.parametrize(
    ("row", "col", "value", "message"),
    [
        (2, 2, 1, "outer"),
        (4, 1, 1, "dry"),
        (0, 1, -1, "nonnegative"),
        (0, 1, -np.inf, "nonnegative"),
        (0, 1, np.nan, "nonnegative"),
    ],
)
def test_boundary_rejects_invalid_seeds(row: int, col: int, value: float, message: str) -> None:
    grid = regular_grid(1.0, 0.0)
    grid.elevation_m[4, 1] = 0
    times = np.full((5, 5), np.inf)
    times[0, 0] = 0
    times[row, col] = value
    with pytest.raises(ValueError, match=message):
        solve_boundary(grid, times)


def test_boundary_requires_at_least_one_seed_and_matching_shape() -> None:
    grid = regular_grid(1.0, 0.0)
    with pytest.raises(ValueError, match="at least one"):
        solve_boundary(grid, np.full((5, 5), np.inf))
    with pytest.raises(ValueError, match="shape"):
        solve_boundary(grid, np.full((5, 4), np.inf))
