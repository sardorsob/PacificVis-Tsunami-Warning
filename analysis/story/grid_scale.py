"""Matched bathymetry coarsening without opening blocked or missing cells."""

import numpy as np
from numpy.typing import NDArray

from analysis.story.bathymetry import BathymetryGrid, FloatArray, source_cell
from analysis.story.fast_marching import solve

BLOCK = 3
WET, DRY, MIXED, MISSING = 0, 1, 2, 3
STATE_NAMES = ("wet", "dry", "mixed", "missing")


def _step(axis: FloatArray, name: str) -> float:
    """Require a regular ascending axis that can be partitioned exactly."""
    if axis.ndim != 1 or axis.size < BLOCK or axis.size % BLOCK:
        raise ValueError(f"Expected an aligned {name} axis divisible by {BLOCK}")
    step = float((axis[-1] - axis[0]) / (axis.size - 1))
    if not (step > 0 and np.allclose(np.diff(axis), step, atol=1e-10, rtol=0)):
        raise ValueError(f"Expected regular ascending {name} pixel centers")
    return step


def coarsen(grid: BathymetryGrid) -> tuple[BathymetryGrid, NDArray[np.uint8]]:
    """Aggregate southwest-aligned 3×3 blocks of geographic pixel centers.

    Only fully wet blocks receive a signed area-weighted mean. All other
    elevations are NaN, with a separate state array distinguishing dry,
    mixed, and missing blocks (missing takes precedence).
    """
    lon, lat, elevation = grid.lon, grid.lat, grid.elevation_m
    _step(lon, "longitude")
    dlat = _step(lat, "latitude")
    if elevation.shape != (lat.size, lon.size):
        raise ValueError("Elevation shape does not match latitude/longitude axes")
    edges = lat[0] + (np.arange(lat.size + 1) - 0.5) * dlat
    if edges[0] < -90 - 1e-10 or edges[-1] > 90 + 1e-10:
        raise ValueError("Latitude pixel edges must not cross a pole")
    rows, cols = lat.size // BLOCK, lon.size // BLOCK
    weights = np.diff(np.sin(np.deg2rad(edges))).reshape(rows, BLOCK)
    # Each latitude strip contributes one cell per native longitude in the block.
    weights /= BLOCK * weights.sum(axis=1, keepdims=True)
    coarse = np.empty((rows, cols), dtype=np.float64)
    state = np.empty((rows, cols), dtype=np.uint8)
    # Bound temporary arrays even on the 58-million-cell native input.
    for first in range(0, rows, 64):
        end = min(first + 64, rows)
        cells = elevation[first * BLOCK : end * BLOCK].reshape(end - first, BLOCK, cols, BLOCK)
        finite = np.isfinite(cells)
        wet = cells < 0
        all_wet = wet.all(axis=(1, 3))
        code = np.where(all_wet, WET, np.where(wet.any(axis=(1, 3)), MIXED, DRY))
        state[first:end] = np.where(finite.all(axis=(1, 3)), code, MISSING)
        # Accumulate deviations from a block member to preserve constant depths exactly.
        center = np.where(finite[:, 1, :, 1], cells[:, 1, :, 1], 0)
        delta = np.where(finite, cells, 0) - center[:, None, :, None]
        mean = center + np.einsum("rycx,ry->rc", delta, weights[first:end])
        coarse[first:end] = np.where(state[first:end] == WET, mean, np.nan)
    return BathymetryGrid(lon[1::BLOCK].copy(), lat[1::BLOCK].copy(), coarse), state


def solve_scale(
    coarse: BathymetryGrid,
    state: NDArray[np.uint8],
    longitude: float,
    latitude: float,
    native_source: tuple[int, int],
) -> FloatArray | None:
    """Solve at the original physical source, or return None for a blocked block."""
    row, col = native_source[0] // BLOCK, native_source[1] // BLOCK
    if state[row, col] != WET:
        return None
    if source_cell(coarse, longitude, latitude) != (row, col):
        raise ValueError("Coarsened source does not match the aligned native source block")
    return solve(coarse, row, col, "fmm", periodic=True)
