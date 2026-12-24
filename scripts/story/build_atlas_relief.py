"""Build the All events atlas's visual-only relief from pinned NOAA ETOPO2v2c.

Run from the repository root: python -m scripts.story.build_atlas_relief
Use --source-root when the verified input archive is in another checkout.
This is a backdrop, not a land-boundary or tsunami-model input.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import cast

import numpy as np
from numpy.typing import NDArray
from PIL import Image
from pyproj import Transformer
from scipy.ndimage import (  # pyright: ignore[reportMissingTypeStubs]
    map_coordinates,  # pyright: ignore[reportUnknownVariableType]
)

from analysis.story.atlas import DISPLAY_CRS, PACIFIC_MAX_LONGITUDE
from analysis.story.bathymetry import EARTH_RADIUS_M, BathymetryGrid, FloatArray
from analysis.story.historical_relief import load_etopo

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "app/src/demos/story/relief.webp"
X_LIMIT, Y_LIMIT = 17_300_000, 8_500_000
PIXEL_M = 5_000
TINT = (53, 80, 102)
BATCH_ROWS = 96
type Alpha = NDArray[np.uint8]
type Surface = NDArray[np.float32]


def _land_only(neighbor: Surface, center: Surface) -> Surface:
    """Keep oceans and missing samples from casting coastal or interior shadows."""
    return np.where(np.isfinite(neighbor) & (neighbor >= 0), neighbor, center)


def geographic_shade(grid: BathymetryGrid) -> Alpha:
    """Shade ETOPO cell centers under northwest light; reserve zero for ocean/NoData."""
    elevation = grid.elevation_m
    rows, cols = elevation.shape
    dy = np.float32(EARTH_RADIUS_M * np.deg2rad(180 / rows))
    dx = np.asarray(
        EARTH_RADIUS_M * np.deg2rad(360 / cols) * np.cos(np.deg2rad(grid.lat)),
        dtype=np.float32,
    )
    alpha = np.empty((rows, cols), dtype=np.uint8)
    for first in range(0, rows, BATCH_ROWS):
        last = min(first + BATCH_ROWS, rows)
        source = elevation[first:last].astype(np.float32)
        land = np.isfinite(source) & (source >= 0)
        center = np.where(land, source, np.float32(0))
        row = np.arange(first, last)
        north = _land_only(elevation[np.minimum(row + 1, rows - 1)].astype(np.float32), center)
        south = _land_only(elevation[np.maximum(row - 1, 0)].astype(np.float32), center)
        east = _land_only(np.roll(source, -1, axis=1), center)
        west = _land_only(np.roll(source, 1, axis=1), center)
        northward = (north - south) / (2 * dy)
        eastward = (east - west) / (2 * dx[row, None])
        shadow = np.tanh(9 * np.maximum(northward - eastward, 0))
        height_tone = np.clip(np.log1p(center / 480) / 2.4, 0, 1)
        alpha[first:last] = np.where(land, 1 + 255 * (0.46 * shadow + 0.12 * height_tone), 0)
    return alpha


def sample_land(shade: Alpha, lon: FloatArray, lat: FloatArray) -> Alpha:
    """Bilinearly sample terrain with longitude wrap and a hard nearest-cell land mask."""
    rows, cols = shade.shape
    col = (lon + 180) * (cols / 360) - 0.5
    row = np.clip((lat + 90) * (rows / 180) - 0.5, 0, rows - 1)
    nearest_col = np.floor(col + 0.5).astype(np.intp) % cols
    nearest_row = np.floor(row + 0.5).astype(np.intp)
    land = shade[nearest_row, nearest_col] > 0
    result = np.zeros(lon.shape, dtype=np.uint8)
    result[land] = cast(
        Alpha, map_coordinates(shade, np.stack((row[land], col[land])), order=1, mode="grid-wrap")
    )
    return result


def project_shade(shade: Alpha, pixel_m: int = PIXEL_M) -> Alpha:
    """Inverse sample north-first Equal Earth pixel centers within the SVG bounds."""
    inverse = Transformer.from_crs(DISPLAY_CRS, 4326, always_xy=True)
    forward = Transformer.from_crs(4326, DISPLAY_CRS, always_xy=True, force_over=True)
    x = np.arange(-X_LIMIT + pixel_m / 2, X_LIMIT, pixel_m)
    y = np.arange(Y_LIMIT - pixel_m / 2, -Y_LIMIT, -pixel_m)
    _, pole_y = forward.transform(PACIFIC_MAX_LONGITUDE, 90)
    _, latitude = inverse.transform(np.zeros_like(y), y)
    edge_x, _ = forward.transform(np.full_like(y, PACIFIC_MAX_LONGITUDE), latitude)
    alpha = np.zeros((len(y), len(x)), dtype=np.uint8)
    # PROJ's inverse can wrap even outside the Equal Earth footprint.
    for first in range(0, len(y), BATCH_ROWS):
        last = min(first + BATCH_ROWS, len(y))
        valid = (np.abs(y[first:last, None]) < pole_y) & (
            np.abs(x[None, :]) < edge_x[first:last, None]
        )
        row, col = np.nonzero(valid)
        lon, lat = inverse.transform(x[col], y[first + row])
        alpha[first + row, col] = sample_land(shade, lon, lat)
    return alpha


def main() -> None:
    """Render the pinned offline asset and report its dimensions and byte size."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=ROOT)
    args = parser.parse_args()
    shade = geographic_shade(load_etopo(args.source_root))
    alpha = project_shade(shade)
    del shade
    mask = Image.fromarray(alpha)
    image = Image.new("RGB", mask.size, TINT)
    image.putalpha(mask)
    image.save(OUTPUT, "WEBP", quality=80, alpha_quality=62, method=3)
    print(f"{OUTPUT}: {image.width} × {image.height}, {OUTPUT.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
