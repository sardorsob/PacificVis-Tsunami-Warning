"""Implicit wet-grid D8 and first-order spherical fast marching, offline."""

from __future__ import annotations

import heapq
import math
from collections.abc import Callable
from typing import Literal, cast

import numpy as np
from numba import njit  # pyright: ignore[reportMissingTypeStubs, reportUnknownVariableType]
from numpy.typing import NDArray

from analysis.story.bathymetry import (
    EARTH_RADIUS_M,
    GRAVITY_M_S2,
    BathymetryGrid,
    FloatArray,
    haversine_m,
)


def _compile[**P, T](function: Callable[P, T]) -> Callable[P, T]:
    """Keep signatures visible across Numba's untyped decorator boundary."""
    return cast(Callable[P, T], njit(function))


@_compile
def _godunov(
    times: FloatArray,
    accepted: np.ndarray[tuple[int, int], np.dtype[np.bool_]],
    r: int,
    c: int,
    periodic: bool,
    dx: float,
    dy: float,
    slow: float,
) -> float:
    """Solve the local upwind equation using only accepted cardinal neighbors."""
    rows, cols = times.shape
    tx = ty = math.inf
    if (periodic or c > 0) and accepted[r, (c - 1) % cols]:
        tx = times[r, (c - 1) % cols]
    if (periodic or c < cols - 1) and accepted[r, (c + 1) % cols]:
        tx = min(tx, times[r, (c + 1) % cols])
    if r > 0 and accepted[r - 1, c]:
        ty = times[r - 1, c]
    if r < rows - 1 and accepted[r + 1, c]:
        ty = min(ty, times[r + 1, c])

    one = min(tx + dx * slow, ty + dy * slow)
    high = max(tx, ty)
    if one <= high:
        return one

    # Solve for the increment above the high neighbor, avoiding cancellation.
    delta = high - min(tx, ty)
    low_step = dx if tx <= ty else dy
    residual = slow * slow - (delta / low_step) ** 2
    if residual <= 0.0:
        return one
    a = 1.0 / dx**2 + 1.0 / dy**2
    b = delta / low_step**2
    return min(one, high + residual / (b + math.sqrt(b * b + a * residual)))


@_compile
def _march(
    slowness: FloatArray,
    seed_indices: NDArray[np.int64],
    seed_seconds: FloatArray,
    fmm: bool,
    periodic: bool,
    dx: FloatArray,
    dy: float,
    horizontal: FloatArray,
    vertical: FloatArray,
    diagonal: FloatArray,
) -> FloatArray:
    """Use one implicit heap; each accepted cell visits its neighbors once."""
    rows, cols = slowness.shape
    times = np.full((rows, cols), np.inf, dtype=np.float64)
    accepted = np.zeros((rows, cols), dtype=np.bool_)
    fixed = np.zeros((rows, cols), dtype=np.bool_)
    queue: list[tuple[float, int]] = [
        (float(seed_seconds[seed]), int(seed_indices[seed])) for seed in range(seed_indices.size)
    ]
    for value, index in queue:
        r, c = divmod(index, cols)
        times[r, c] = value
        fixed[r, c] = True
    heapq.heapify(queue)
    while queue:
        time, index = heapq.heappop(queue)
        r, c = divmod(index, cols)
        if accepted[r, c]:
            continue
        accepted[r, c] = True
        for dr in (-1, 0, 1):
            rr = r + dr
            if rr < 0 or rr >= rows:
                continue
            for dc in (-1, 0, 1):
                if (dr == 0 and dc == 0) or (fmm and dr != 0 and dc != 0):
                    continue
                cc = c + dc
                if periodic:
                    cc %= cols
                elif cc < 0 or cc >= cols:
                    continue
                if accepted[rr, cc] or fixed[rr, cc] or slowness[rr, cc] == 0:
                    continue
                if fmm:
                    candidate = _godunov(
                        times,
                        accepted,
                        rr,
                        cc,
                        periodic,
                        float(dx[rr]),
                        dy,
                        float(slowness[rr, cc]),
                    )
                else:
                    if dr and dc:
                        if slowness[r, cc] == 0 or slowness[rr, c] == 0:
                            continue
                        length = diagonal[min(r, rr)]
                    elif dr:
                        length = vertical[min(r, rr)]
                    else:
                        length = horizontal[r]
                    candidate = time + float(length * (slowness[r, c] + slowness[rr, cc])) / 2
                if candidate < times[rr, cc]:
                    times[rr, cc] = candidate
                    heapq.heappush(queue, (candidate, rr * cols + cc))
    return times


def solve(
    grid: BathymetryGrid,
    row: int,
    col: int,
    method: Literal["d8", "fmm"],
    *,
    periodic: bool = True,
) -> FloatArray:
    """Return seconds from a wet source pixel; dry and disconnected cells are inf.

    D8 preserves the trapezoidal haversine graph costs. FMM uses target-cell
    slowness and local spherical metric spacings, with no diagonal dry-cell
    shortcuts. Longitude wraps only for periodic global grids; latitude never does.
    """
    if method not in ("d8", "fmm"):
        raise ValueError(f"Unknown marching method: {method}")
    if not (0 <= row < grid.lat.size and 0 <= col < grid.lon.size):
        raise ValueError("Source pixel is outside the grid")
    seeds = np.array([row * grid.lon.size + col], dtype=np.int64)
    return _solve_seeds(grid, seeds, np.zeros(1), method == "fmm", periodic)


def solve_boundary(grid: BathymetryGrid, boundary_seconds: FloatArray) -> FloatArray:
    """March from fixed wet-edge arrival times on a closed regional grid.

    Finite nonnegative inputs are fixed outer-ring values, accepted in priority
    order rather than ahead of the front. All other pixels must have +inf as
    input; unseeded wet edge pixels remain traversable.
    """
    if boundary_seconds.ndim != 2 or boundary_seconds.shape != grid.elevation_m.shape:
        raise ValueError("Boundary seconds shape must match the elevation grid")
    if np.any(np.isnan(boundary_seconds) | (boundary_seconds < 0)):
        raise ValueError("Boundary seconds must be nonnegative finite values or +inf")
    seeded = np.isfinite(boundary_seconds)
    if np.any(seeded[1:-1, 1:-1]):
        raise ValueError("Finite boundary seconds belong on the outer ring only")
    seeds = np.asarray(np.flatnonzero(seeded), dtype=np.int64)
    if seeds.size == 0:
        raise ValueError("Boundary solve requires at least one finite wet-edge time")
    seconds = np.asarray(boundary_seconds.ravel()[seeds], dtype=np.float64)
    return _solve_seeds(grid, seeds, seconds, True, False)


def _solve_seeds(
    grid: BathymetryGrid,
    seed_indices: NDArray[np.int64],
    seed_seconds: FloatArray,
    fmm: bool,
    periodic: bool,
) -> FloatArray:
    """Validate the grid and compile its metric and wet slowness for a solve."""
    lon, lat = grid.lon, grid.lat
    if lon.ndim != 1 or lat.ndim != 1 or len(lon) < 2 or len(lat) < 2:
        raise ValueError("Expected at least two longitude and latitude pixel centers")
    if grid.elevation_m.shape != (len(lat), len(lon)):
        raise ValueError("Elevation shape does not match latitude/longitude axes")
    dlon = float((lon[-1] - lon[0]) / (len(lon) - 1))
    dlat = float((lat[-1] - lat[0]) / (len(lat) - 1))
    if not (
        0 < dlon <= 180
        and 0 < dlat < 180
        and -90 < lat[0] < lat[-1] < 90
        and np.allclose(np.diff(lon), dlon, rtol=0, atol=1e-10)
        and np.allclose(np.diff(lat), dlat, rtol=0, atol=1e-10)
    ):
        raise ValueError("Expected regular ascending longitude and nonpolar latitude centers")
    if periodic:
        if len(lon) < 3 or not math.isclose(dlon * len(lon), 360, rel_tol=0, abs_tol=1e-9):
            raise ValueError("Periodic longitude requires a complete global axis")
        dlon = 360 / len(lon)
    wet = np.isfinite(grid.elevation_m) & (grid.elevation_m < 0)
    if not np.all(wet.ravel()[seed_indices]):
        raise ValueError("Source pixel is dry or NoData; no relocation")
    slowness = np.zeros(wet.shape, dtype=np.float64)
    slowness[wet] = 1 / np.sqrt(-GRAVITY_M_S2 * grid.elevation_m[wet])
    return _march(
        slowness,
        seed_indices,
        seed_seconds,
        fmm,
        periodic,
        EARTH_RADIUS_M * np.radians(dlon) * np.cos(np.radians(lat)),
        EARTH_RADIUS_M * math.radians(dlat),
        haversine_m(0, lat, dlon, lat),
        haversine_m(0, lat[:-1], 0, lat[1:]),
        haversine_m(0, lat[:-1], dlon, lat[1:]),
    )
