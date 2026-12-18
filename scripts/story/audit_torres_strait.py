"""Compare local wet-cell connectivity and travel hours across pinned GEBCO grids."""

from __future__ import annotations

import argparse
import csv
import heapq
import sys
from hashlib import sha256
from io import BytesIO
from math import floor
from pathlib import Path
from typing import Literal

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from analysis.story.bathymetry import (  # noqa: E402
    GEBCO_ROOT,
    REFINEMENT_HASH,
    SOURCE_HASHES,
    BathymetryGrid,
    FloatArray,
    haversine_m,
    load_bathymetry,
)
from analysis.story.fast_marching import solve  # noqa: E402

TILE = GEBCO_ROOT / "S30E120.earth_gebco_01m_p.jp2"
TILE_SHA = "cb4d2e454260c675b861d62fe2a4b108af10b8014bc9bbfe648831a7b0abe6ed"
TILE_BOUNDS = (120, 150, -30, 0)
EXTENTS = {"narrow": (140, 144, -11, -9), "wide": (139, 145, -12, -8)}
WEST = (140.25, -10.25)
EAST = (143.75, -10.25)
type Pixel = tuple[int, int]
type Bounds = tuple[int, int, int, int]
type Row = dict[str, str | float | int | bool | None]


def crop(grid: BathymetryGrid, bounds: Bounds) -> BathymetryGrid:
    west, east, south, north = bounds
    xs = (west <= grid.lon) & (grid.lon < east)
    ys = (south <= grid.lat) & (grid.lat < north)
    return BathymetryGrid(grid.lon[xs], grid.lat[ys], grid.elevation_m[np.ix_(ys, xs)])


def load_tile(source_root: Path) -> BathymetryGrid:
    path = source_root / TILE
    payload = path.read_bytes()
    if sha256(payload).hexdigest() != TILE_SHA:
        raise ValueError(f"GEBCO tile SHA-256 mismatch: {path}")
    with Image.open(BytesIO(payload)) as image:
        if image.mode != "I;16" or image.size != (1800, 1800) or image.format != "JPEG2000":
            raise ValueError(f"Unexpected tile encoding or size: {path}")
        # Signed 16-bit JP2 is decoded by Pillow as unsigned +32768, north row first.
        elevation_m = np.asarray(image, dtype=np.float64)[::-1].copy() - 32768
    elevation_m[elevation_m == -32768] = np.nan
    offsets = (np.arange(1800) + 0.5) / 60
    return BathymetryGrid(120 + offsets, -30 + offsets, elevation_m)


def orientation_check(tile: BathymetryGrid, six_min: BathymetryGrid) -> dict[str, float]:
    """Compare aligned 6×6 block means to 6′ elevations, without changing either solver grid."""
    coarse = crop(six_min, TILE_BOUNDS)
    if (
        coarse.elevation_m.shape != (300, 300)
        or not np.allclose(tile.lon.reshape(300, 6).mean(axis=1), coarse.lon, atol=1e-10, rtol=0)
        or not np.allclose(tile.lat.reshape(300, 6).mean(axis=1), coarse.lat, atol=1e-10, rtol=0)
    ):
        raise ValueError("GEBCO tile does not align with 6′ reference")
    reduced = tile.elevation_m.reshape(300, 6, 300, 6).mean(axis=(1, 3))

    def score(candidate: FloatArray) -> tuple[float, float]:
        shared = np.isfinite(candidate) & np.isfinite(coarse.elevation_m)
        fine_z, coarse_z = candidate[shared], coarse.elevation_m[shared]
        return (
            float(np.asarray(np.corrcoef(fine_z, coarse_z), dtype=np.float64).item(1)),
            int(np.count_nonzero((fine_z < 0) == (coarse_z < 0))) / len(fine_z),
        )

    correlation, agreement = score(reduced)
    flipped_lat, _ = score(reduced[::-1])
    flipped_lon, _ = score(reduced[:, ::-1])
    if not (
        correlation >= 0.9
        and agreement >= 0.9
        and correlation - max(flipped_lat, flipped_lon) >= 0.1
    ):
        raise ValueError("GEBCO tile does not pass signed elevation/orientation check against 6′")
    return dict(
        tile_6m_block_correlation=correlation,
        tile_6m_wet_sign_agreement=agreement,
        tile_6m_flipped_lat_correlation=flipped_lat,
        tile_6m_flipped_lon_correlation=flipped_lon,
    )


def containing_pixel(
    grid: BathymetryGrid, lon: float, lat: float, resolution_minutes: int
) -> Pixel:
    """Choose an unmodified containing pixel, with internal ties assigned north/east."""
    step = resolution_minutes / 60

    def index(axis: FloatArray, coordinate: float) -> int:
        # Compute in integer arcminute registration so rounding cannot decide an exact tie.
        lower_edge_minutes = round(float(axis[0]) * 60 - resolution_minutes / 2)
        pos = (coordinate * 60 - lower_edge_minutes) / resolution_minutes
        pixel = floor(pos)
        if not 0 <= pixel < len(axis) or not np.isclose(
            axis[pixel], lower_edge_minutes / 60 + (pixel + 0.5) * step, atol=1e-10, rtol=0
        ):
            raise ValueError("Fixed endpoint is outside crop or pixel registration is incompatible")
        return pixel

    return index(grid.lat, lat), index(grid.lon, lon)


def bottleneck_depth_m(elevation_m: FloatArray, start: Pixel, end: Pixel) -> float | None:
    """Largest positive depth threshold joining endpoints with four-neighbor wet cells."""
    depth = -elevation_m
    if not (0 < depth[start] < np.inf and 0 < depth[end] < np.inf):
        return None
    best = np.zeros_like(depth)
    best[start] = depth[start]
    queue = [(-float(depth[start]), start)]
    rows, cols = depth.shape
    while queue:
        negative_depth, (row, col) = heapq.heappop(queue)
        threshold = -negative_depth
        if threshold < best[row, col]:
            continue
        if (row, col) == end:
            return threshold
        for rr, cc in ((row - 1, col), (row + 1, col), (row, col - 1), (row, col + 1)):
            if 0 <= rr < rows and 0 <= cc < cols and 0 < depth[rr, cc] < np.inf:
                candidate = min(threshold, float(depth[rr, cc]))
                if candidate > best[rr, cc]:
                    best[rr, cc] = candidate
                    heapq.heappush(queue, (-candidate, (rr, cc)))
    return None


def audit_extent(grid: BathymetryGrid, minutes: int, extent: str, bounds: Bounds) -> Row:
    region = crop(grid, bounds)
    rows, cols = region.elevation_m.shape
    west, east, south, north = bounds
    if rows * minutes != (north - south) * 60 or cols * minutes != (east - west) * 60:
        raise ValueError("GEBCO crop is not aligned to its declared extent")
    wet = np.isfinite(region.elevation_m) & (region.elevation_m < 0)
    start = containing_pixel(region, *WEST, minutes)
    end = containing_pixel(region, *EAST, minutes)
    threshold = bottleneck_depth_m(region.elevation_m, start, end)
    result: Row = dict(
        resolution_arcmin=minutes,
        extent=extent,
        west_deg=west,
        east_deg=east,
        south_deg=south,
        north_deg=north,
        rows=rows,
        cols=cols,
        cells=rows * cols,
        wet_cells=int(np.count_nonzero(wet)),
        wet_fraction=float(np.mean(wet)),
        nodata_cells=int(np.count_nonzero(~np.isfinite(region.elevation_m))),
        four_connected=threshold is not None,
        bottleneck_depth_m=threshold,
        endpoint_policy="containing pixel; exact ties north/east; never relocated",
        scope="bounded regional sensitivity only; no global path or event inference",
    )
    for name, (lon, lat), (r, c) in (("west", WEST, start), ("east", EAST, end)):
        x, y = float(region.lon[c]), float(region.lat[r])
        z = float(region.elevation_m[r, c])
        result.update(
            {
                f"{name}_requested_lon_deg": lon,
                f"{name}_requested_lat_deg": lat,
                f"{name}_row": r,
                f"{name}_col": c,
                f"{name}_pixel_lon_deg": x,
                f"{name}_pixel_lat_deg": y,
                f"{name}_pixel_elevation_m": z if np.isfinite(z) else None,
                f"{name}_offset_km": float(haversine_m(lon, lat, x, y)) / 1000,
                f"{name}_wet": bool(wet[r, c]),
            }
        )
    for method in ("d8", "fmm"):
        method_name: Literal["d8", "fmm"] = method
        seconds = (
            float(solve(region, *start, method_name, periodic=False)[end])
            if wet[start] and wet[end]
            else float("inf")
        )
        result[f"{method}_hours"] = seconds / 3600 if np.isfinite(seconds) else None
        result[f"{method}_state"] = (
            "dry_or_nodata_endpoint"
            if not (wet[start] and wet[end])
            else "finite"
            if np.isfinite(seconds)
            else "disconnected"
        )
    return result


def grid_provenance(minutes: int) -> tuple[Path, str]:
    if minutes == 1:
        return TILE, TILE_SHA
    digest = {6: REFINEMENT_HASH, 10: SOURCE_HASHES[10]}[minutes]
    return GEBCO_ROOT / f"earth_gebco_{minutes:02d}m_p.grd", digest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-root", type=Path, required=True, help="Checkout with pinned grids"
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    coarse = load_bathymetry(args.source_root, 10)
    medium = load_bathymetry(args.source_root, 6)
    fine = load_tile(args.source_root)
    orientation = orientation_check(fine, medium)
    rows: list[Row] = []
    for minutes, grid in ((10, coarse), (6, medium), (1, fine)):
        source, digest = grid_provenance(minutes)
        for extent, bounds in EXTENTS.items():
            row = audit_extent(grid, minutes, extent, bounds)
            row.update(source_path=str(source), sha256=digest, **orientation)
            rows.append(row)
    with args.output.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
