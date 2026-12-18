"""Pinned ETOPO2v2c and a conditional Torres Strait mask sensitivity."""

from __future__ import annotations

from hashlib import file_digest
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from analysis.story.bathymetry import BathymetryGrid, FloatArray

ETOPO_PATH = Path("data/raw/etopo/ETOPO2v2c_i2_LSB.zip")
ETOPO_SHA256 = "cff5e7344e251c29f0ccd51ef86128658c4194e806090687575cc3efe085a664"
ETOPO_HEADER = dict(
    NCOLS="10800",
    NROWS="5400",
    XLLCORNER="-180.000000",
    YLLCORNER="-90.000000",
    CELLSIZE="0.03333333333",
    NODATA_VALUE="-32768",
    BYTEORDER="LSBFIRST",
    NUMBERTYPE="2_BYTE_INTEGER",
    MIN_VALUE="-10791",
    MAX_VALUE="8440",
)
SOUTH_DEG = -12.0
NORTH_DEG = -8.0
WEST_EDGE_DEG = 142.5
type Row = dict[str, str | int | float | bool | None]


def load_etopo(root: Path) -> BathymetryGrid:
    """Load the pinned 2′ cell-registered, signed relief without extracting files."""
    path = root / ETOPO_PATH
    if path.resolve() != root.resolve() / ETOPO_PATH:
        raise ValueError(f"Unexpected ETOPO archive path: {path}")
    header = f"{ETOPO_PATH.stem}.hdr"
    binary = f"{ETOPO_PATH.stem}.bin"
    rows, cols = int(ETOPO_HEADER["NROWS"]), int(ETOPO_HEADER["NCOLS"])
    with path.open("rb") as handle:
        if file_digest(handle, "sha256").hexdigest() != ETOPO_SHA256:
            raise ValueError(f"ETOPO ZIP SHA-256 mismatch: {path}")
        handle.seek(0)
        with ZipFile(handle) as archive:
            if sorted(archive.namelist()) != sorted((header, binary)):
                raise ValueError("Unexpected ETOPO archive members")
            if archive.getinfo(header).file_size != 196 or archive.getinfo(binary).file_size != (
                2 * rows * cols
            ):
                raise ValueError("Unexpected ETOPO member lengths")
            lines = archive.read(header).decode("ascii").splitlines()
            metadata = dict(line.split() for line in lines)
            if metadata != ETOPO_HEADER or len(lines) != len(metadata):
                raise ValueError("Unexpected ETOPO raster header")
            raw = np.frombuffer(archive.read(binary), dtype="<i2").reshape(rows, cols)
    # The archive has north-first rows. Use the exact 2′ interval, not the
    # rounded decimal cell size in the header, to preserve global registration.
    elevation = raw[::-1].astype(np.float64)
    del raw
    elevation[elevation == int(ETOPO_HEADER["NODATA_VALUE"])] = np.nan
    lon = -180 + (np.arange(cols, dtype=np.float64) + 0.5) / 30
    lat = -90 + (np.arange(rows, dtype=np.float64) + 0.5) / 30
    return BathymetryGrid(lon, lat, elevation)


def _intervention(grid: BathymetryGrid) -> tuple[int, int, int, float, float]:
    """Locate the fixed intervention and require both adjacent cap cells on land."""
    if (
        grid.lon.ndim != 1
        or grid.lat.ndim != 1
        or grid.elevation_m.shape != (len(grid.lat), len(grid.lon))
        or not np.all(np.diff(grid.lon) > 0)
        or not np.all(np.diff(grid.lat) > 0)
    ):
        raise ValueError("Closure requires aligned, ascending longitude and latitude centers")
    col = int(np.searchsorted(grid.lon, WEST_EDGE_DEG, side="right"))
    south, north = (int(np.searchsorted(grid.lat, bound)) for bound in (SOUTH_DEG, NORTH_DEG))
    if not (0 < col < len(grid.lon) and 0 < south < north < len(grid.lat)):
        raise ValueError("Grid must include the fixed closure band and both caps")
    south_cap = float(grid.elevation_m[south - 1, col])
    north_cap = float(grid.elevation_m[north, col])
    if not (0 <= south_cap < np.inf and 0 <= north_cap < np.inf):
        raise ValueError("Torres closure requires both adjacent caps to be finite land")
    return col, south, north, south_cap, north_cap


def _wet(elevation: FloatArray) -> np.ndarray[tuple[int, ...], np.dtype[np.bool_]]:
    """Use the same signed, finite wet-cell predicate as the solver."""
    return np.isfinite(elevation) & (elevation < 0)


def close_torres(grid: BathymetryGrid) -> BathymetryGrid:
    """Zero only wet cells in the land-capped, first-east column at [-12,-8)."""
    col, south, north, _, _ = _intervention(grid)
    elevation = grid.elevation_m.copy()
    column = elevation[south:north, col]
    column[_wet(column)] = 0.0
    return BathymetryGrid(grid.lon.copy(), grid.lat.copy(), elevation)


def corridor_audit(grid: BathymetryGrid, closed: BathymetryGrid, minutes: int) -> list[Row]:
    """Check exact mask scope and fixed-endpoint topology in both original boxes."""
    from scripts.story.audit_torres_strait import (
        EAST,
        EXTENTS,
        WEST,
        bottleneck_depth_m,
        containing_pixel,
        crop,
    )

    col, south, north, south_cap, north_cap = _intervention(grid)
    if not (
        np.array_equal(grid.lon, closed.lon)
        and np.array_equal(grid.lat, closed.lat)
        and grid.elevation_m.shape == closed.elevation_m.shape
    ):
        raise ValueError("Closure changed the grid geometry")
    # Keep the exact comparison bounded even when auditing a global 2′ raster.
    for start in range(0, len(grid.lat), 128):
        stop = min(start + 128, len(grid.lat))
        original = grid.elevation_m[start:stop]
        altered = closed.elevation_m[start:stop]
        if not (
            np.array_equal(original[:, :col], altered[:, :col], equal_nan=True)
            and np.array_equal(original[:, col + 1 :], altered[:, col + 1 :], equal_nan=True)
        ):
            raise ValueError("Closure changed cells outside the intervention column")
    expected = grid.elevation_m[:, col].copy()
    wet_band = _wet(expected[south:north])
    expected[south:north][wet_band] = 0.0
    if not np.array_equal(expected, closed.elevation_m[:, col], equal_nan=True):
        raise ValueError(
            "Closure changed other cells or missed a wet cell in the intervention band"
        )

    results: list[Row] = []
    for name, bounds in EXTENTS.items():
        native = crop(grid, bounds)
        masked = crop(closed, bounds)
        west, east, lower, upper = bounds
        rows, cols = native.elevation_m.shape
        if rows * minutes != (upper - lower) * 60 or cols * minutes != (east - west) * 60:
            raise ValueError("Corridor crop is not aligned to its declared resolution")
        west_cell = containing_pixel(native, *WEST, minutes)
        east_cell = containing_pixel(native, *EAST, minutes)
        before = bottleneck_depth_m(native.elevation_m, west_cell, east_cell)
        after = bottleneck_depth_m(masked.elevation_m, west_cell, east_cell)
        native_wet = int(np.count_nonzero(_wet(native.elevation_m)))
        closed_wet = int(np.count_nonzero(_wet(masked.elevation_m)))
        if after is not None:
            raise ValueError(f"Torres closure did not block the fixed endpoints in the {name} box")
        results.append(
            dict(
                extent=name,
                resolution_arcmin=minutes,
                closure_column_lon_deg=float(grid.lon[col]),
                south_cap_lat_deg=float(grid.lat[south - 1]),
                south_cap_elevation_m=south_cap,
                north_cap_lat_deg=float(grid.lat[north]),
                north_cap_elevation_m=north_cap,
                land_caps_valid=True,
                only_wet_band_changed=True,
                wet_cells_changed_total=int(np.count_nonzero(wet_band)),
                wet_cells_changed_in_box=native_wet - closed_wet,
                native_wet_cells=native_wet,
                closed_wet_cells=closed_wet,
                native_west_wet=bool(_wet(native.elevation_m)[west_cell]),
                native_east_wet=bool(_wet(native.elevation_m)[east_cell]),
                closed_west_wet=bool(_wet(masked.elevation_m)[west_cell]),
                closed_east_wet=bool(_wet(masked.elevation_m)[east_cell]),
                native_four_connected=before is not None,
                closed_four_connected=after is not None,
                native_bottleneck_depth_m=before,
                closed_bottleneck_depth_m=after,
                connectivity_state="blocked_by_closure"
                if before is not None
                else "native_already_blocked",
            )
        )
    return results
