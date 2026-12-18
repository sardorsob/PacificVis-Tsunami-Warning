"""Offline GEBCO wet-cell travel times, an experimental first-path approximation."""

from __future__ import annotations

import math
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import cast

import h5py  # pyright: ignore[reportMissingTypeStubs]
import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.sparse import csr_matrix  # pyright: ignore[reportMissingTypeStubs]
from scipy.sparse.csgraph import (  # pyright: ignore[reportMissingTypeStubs]
    dijkstra,  # pyright: ignore[reportUnknownVariableType]
)

EARTH_RADIUS_M = 6_371_000
GRAVITY_M_S2 = 9.81
GEBCO_ROOT = Path("data/raw/gebco")
REFINEMENT_HASH = "88045b5a43f8306230bfefe366c8728ee3253185d820168b1973e6af2995f4f2"
# The original comparison exports these two hashes as its input manifest.
SOURCE_HASHES = {
    10: "904cfa2d3571b6225262bc0b698eb2cb5ee3004dbb51fc3c421f9aa082143158",
    20: "37c37e01d146c8c587e706183cbdded4fb45a82ced13cdef381848e1e71f533d",
}

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class BathymetryGrid:
    """Regular pixel-center coordinates, signed meters, and NaN for NoData."""

    lon: FloatArray
    lat: FloatArray
    elevation_m: FloatArray


def load_bathymetry(source_root: Path, resolution_minutes: int) -> BathymetryGrid:
    """Read one hash-pinned GMT GEBCO grid, without repair or resampling."""
    digest = REFINEMENT_HASH if resolution_minutes == 6 else SOURCE_HASHES.get(resolution_minutes)
    if digest is None:
        raise ValueError(f"Unknown pinned GEBCO resolution: {resolution_minutes}")
    relative = GEBCO_ROOT / f"earth_gebco_{resolution_minutes:02d}m_p.grd"
    path = source_root / relative
    if path.resolve() != source_root.resolve() / relative:
        raise ValueError(f"Unexpected GEBCO snapshot path: {path}")
    payload = path.read_bytes()
    if sha256(payload).hexdigest() != digest:
        raise ValueError(f"GEBCO SHA-256 mismatch: {path}")

    with h5py.File(BytesIO(payload), "r") as dataset:
        lon_source, lat_source, z_source = (
            dataset["lon"],
            dataset["lat"],
            dataset["z"],
        )
        if not (
            isinstance(lon_source, h5py.Dataset)
            and isinstance(lat_source, h5py.Dataset)
            and isinstance(z_source, h5py.Dataset)
        ):
            raise ValueError(f"Missing GEBCO coordinate or elevation dataset: {path}")
        if (
            np.asarray(cast(ArrayLike, dataset.attrs["node_offset"])).tolist() != [1]
            or lon_source.attrs["units"] != b"degrees_east"
            or lat_source.attrs["units"] != b"degrees_north"
            or z_source.attrs["long_name"] != b"elevation (m)"
            or z_source.dtype != np.dtype("int16")  # pyright: ignore[reportUnknownMemberType]
            or "scale_factor" in z_source.attrs
            or "add_offset" in z_source.attrs
            or np.asarray(cast(ArrayLike, z_source.attrs["_FillValue"])).tolist() != [-32768]
        ):
            raise ValueError(f"Unexpected GEBCO registration, units, encoding or fill: {path}")
        lon = np.asarray(cast(ArrayLike, lon_source[:]), dtype=np.float64)
        lat = np.asarray(cast(ArrayLike, lat_source[:]), dtype=np.float64)
        elevation = np.asarray(cast(ArrayLike, z_source[:]), dtype=np.float64)

    step = resolution_minutes / 60
    columns, rows = 21_600 // resolution_minutes, 10_800 // resolution_minutes
    if (
        elevation.shape != (rows, columns)
        or lon.shape != (columns,)
        or lat.shape != (rows,)
        or not np.allclose(lon, -180 + (np.arange(columns) + 0.5) * step, atol=1e-10, rtol=0)
        or not np.allclose(lat, -90 + (np.arange(rows) + 0.5) * step, atol=1e-10, rtol=0)
    ):
        raise ValueError(f"Unexpected GEBCO shape, axis direction, coverage or spacing: {path}")
    elevation[elevation == -32768] = np.nan
    return BathymetryGrid(lon, lat, elevation)


def haversine_m(lon1: ArrayLike, lat1: ArrayLike, lon2: ArrayLike, lat2: ArrayLike) -> FloatArray:
    """Broadcast spherical great-circle distances in meters over lon/lat degrees."""
    phi1 = np.radians(np.asarray(lat1, dtype=np.float64))
    phi2 = np.radians(np.asarray(lat2, dtype=np.float64))
    delta_lon = np.radians(np.asarray(lon2, dtype=np.float64) - np.asarray(lon1, dtype=np.float64))
    a = np.sin((phi2 - phi1) / 2) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(delta_lon / 2) ** 2
    return np.asarray(2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(np.clip(a, 0, 1))), dtype=np.float64)


def build_graph(grid: BathymetryGrid, *, constant_depth_m: float | None = None) -> csr_matrix:
    """Compile reusable symmetric costs on 8-neighbor wet cells; no corner cutting.

    Edge length is haversine distance and edge slowness is the endpoint mean.
    Only longitude wraps. A constant depth changes costs, not the wet mask.
    """
    wet = np.isfinite(grid.elevation_m) & (grid.elevation_m < 0)
    rows, columns = wet.shape
    slowness = np.zeros(wet.shape, dtype=np.float64)
    if constant_depth_m is None:
        slowness[wet] = 1 / np.sqrt(-GRAVITY_M_S2 * grid.elevation_m[wet])
    else:
        if not (math.isfinite(constant_depth_m) and constant_depth_m > 0):
            raise ValueError("Constant depth must be positive and finite")
        slowness[wet] = 1 / math.sqrt(GRAVITY_M_S2 * constant_depth_m)

    starts: list[NDArray[np.int32]] = []
    ends: list[NDArray[np.int32]] = []
    costs: list[FloatArray] = []
    # Four forward directions; mirror them once to make exact symmetric costs.
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
        current = wet[: rows - dr]
        next_row = wet[dr:]
        permitted = current & np.roll(next_row, -dc, axis=1)
        if dr and dc:
            permitted &= next_row & np.roll(current, -dc, axis=1)
        r, c = np.nonzero(permitted)
        rr, cc = r + dr, (c + dc) % columns
        # The regular angular step lets us compute spherical length once per row.
        lengths = haversine_m(
            0.0,
            grid.lat[: rows - dr],
            dc * (360 / columns),
            grid.lat[dr:],
        )
        starts.append((r * columns + c).astype(np.int32))
        ends.append((rr * columns + cc).astype(np.int32))
        costs.append(lengths[r] * (slowness[r, c] + slowness[rr, cc]) / 2)
    return csr_matrix(
        (
            np.concatenate(costs + costs),
            (np.concatenate(starts + ends), np.concatenate(ends + starts)),
        ),
        shape=(rows * columns, rows * columns),
    )


def source_cell(grid: BathymetryGrid, source_lon: float, source_lat: float) -> tuple[int, int]:
    """Find the containing pixel; reject land and NoData rather than relocating."""
    if not (math.isfinite(source_lon) and math.isfinite(source_lat)):
        raise ValueError("Source coordinates must be finite")
    dlon = 360 / len(grid.lon)
    dlat = float((grid.lat[-1] - grid.lat[0]) / (len(grid.lat) - 1))
    south = float(grid.lat[0]) - dlat / 2
    north = float(grid.lat[-1]) + dlat / 2
    if not (south <= source_lat <= north):
        raise ValueError("Source latitude outside grid")
    column = int(((source_lon - (float(grid.lon[0]) - dlon / 2)) % 360) / dlon) % len(grid.lon)
    row = min(int((source_lat - south) / dlat), len(grid.lat) - 1)
    depth = float(grid.elevation_m[row, column])
    if not (math.isfinite(depth) and depth < 0):
        raise ValueError(f"Source pixel ({row}, {column}) is dry or NoData; no relocation")
    return row, column


def travel_time_seconds(
    grid: BathymetryGrid,
    graph: csr_matrix,
    source_lon: float,
    source_lat: float,
) -> FloatArray:
    """Return wet-path times from the source pixel; unreachable cells stay inf."""
    row, column = source_cell(grid, source_lon, source_lat)
    if cast(tuple[int, int], graph.shape) != (grid.elevation_m.size, grid.elevation_m.size):
        raise ValueError("Travel-time graph shape does not match grid")
    index = row * len(grid.lon) + column
    # The matrix stores both directions explicitly; avoid constructing a transpose.
    times = np.asarray(
        cast(ArrayLike, dijkstra(graph, directed=True, indices=index)), dtype=np.float64
    )
    return times.reshape(grid.elevation_m.shape)
