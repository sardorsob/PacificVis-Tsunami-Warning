"""Reconcile native exact zeros, checked research PNG pixels and geometric land coverage."""

import argparse
import csv
import io
import json
import re
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from typing import cast

import h5py  # pyright: ignore[reportMissingTypeStubs]
import numpy as np
from numpy.typing import ArrayLike, NDArray
from PIL import Image
from shapely.geometry import Polygon, box  # pyright: ignore[reportMissingTypeStubs]
from shapely.geometry.base import BaseGeometry  # pyright: ignore[reportMissingTypeStubs]

from scripts.story.preview_tsusy import HEIGHT, LAND, WIDTH, encode, pixel_centres
from scripts.story.screen_pacific_observations import checked_bytes
from scripts.story.screen_tsusy import GRID_SHAPE, RAW, ROOT, STEP, STORY, FloatArray
from scripts.story.validate_tsusy_sources import MANIFEST, MANIFEST_SHA

PLAYER_SHA = "91fac0fc5ab0ac48338ead47c4fba9ba8112b5e99e2b0af70e09d1da545e319c"
LAND_PATH = "app/src/demos/story/land-110m.svgpath"
METERS_PER_PIXEL = 20_000
type Pixel = tuple[int, int]
type Sample = tuple[int, int, int, int, bool]  # row, col, native lon index, lat index, isolated
type Indices = NDArray[np.intp]
type ByteImage = NDArray[np.uint8]


@lru_cache(maxsize=1)
def _land_geometry(path: str) -> BaseGeometry:
    """Interpret the pinned absolute M/L/Z rings with the player's even-odd rule."""
    rings = path.split("Z")
    if not rings or rings[-1].strip():
        raise ValueError("unclosed land ring")
    land: BaseGeometry = Polygon()
    for ring in rings[:-1]:
        ring = ring.strip()
        if not re.fullmatch(r"M-?\d+ -?\d+(?:L-?\d+ -?\d+)+", ring):
            raise ValueError("unsupported land path syntax")
        points = [(int(a), int(b)) for a, b in re.findall(r"[ML](-?\d+) (-?\d+)", ring)]
        if len(set(points)) < 3:
            continue  # A retraced line/point has no filled area.
        polygon = Polygon(points)
        if not polygon.is_valid:
            raise ValueError("invalid land path ring")
        land = land.symmetric_difference(polygon)
    return land


def land_footprints(path: str, pixels: list[Pixel]) -> list[str]:
    """Classify pixel footprints by geometric land coverage, not browser antialiasing."""
    land = _land_geometry(path)
    result: list[str] = []
    for row, col in pixels:
        x = (col - WIDTH / 2) * METERS_PER_PIXEL
        y = (row - HEIGHT / 2) * METERS_PER_PIXEL
        footprint = box(x, y, x + METERS_PER_PIXEL, y + METERS_PER_PIXEL)
        area = land.intersection(footprint).area
        result.append("covered" if area == footprint.area else "partial" if area > 0 else "clear")
    return result


def reconcile_zeros(
    values: FloatArray, ix: Indices, iy: Indices, png: ByteImage
) -> tuple[int, int, list[Sample]]:
    """Check all decoded PNG bytes and map each exact-zero pixel to its native cell."""
    if values.ndim != 2 or png.ndim != 2 or ix.shape != png.shape or iy.shape != png.shape:
        raise ValueError("native / PNG mapping shape mismatch")
    valid = (ix >= 0) & (iy >= 0)
    expected = np.full(png.shape, 255, dtype=np.uint8)
    expected[valid] = encode(values[ix[valid], iy[valid]])
    if not np.array_equal(png, expected):
        raise ValueError("decoded PNG / native encode mismatch")

    nx, ny = values.shape
    nz_x, nz_y = np.nonzero(values == 0)
    isolated = np.ones(nz_x.shape, dtype=np.bool_)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            if dx == dy == 0:
                continue
            neighbor_y = nz_y + dy
            legal_y = (neighbor_y >= 0) & (neighbor_y < ny)
            isolated[legal_y] &= ~np.isfinite(
                values[(nz_x[legal_y] + dx) % nx, neighbor_y[legal_y]]
            )
    isolated_cells = set(zip(nz_x[isolated].tolist(), nz_y[isolated].tolist(), strict=True))
    samples: list[Sample] = []
    for row, col in zip(*np.nonzero(png == 0), strict=True):
        x, y = int(ix[row, col]), int(iy[row, col])
        if values[x, y] != 0:
            raise ValueError("PNG zero is not an exact native zero")
        samples.append((int(row), int(col), x, y, (x, y) in isolated_cells))
    return int(nz_x.size), len(isolated_cells), samples


def _image(payload: bytes) -> ByteImage:
    with Image.open(io.BytesIO(payload)) as image:
        if image.format != "PNG" or image.mode != "L" or image.size != (WIDTH, HEIGHT):
            raise ValueError("unexpected PNG registration or value representation")
        if any(k in image.info for k in ("transparency", "icc_profile", "gamma", "srgb")):
            raise ValueError("PNG has metadata that can change browser-decoded channel values")
        return np.asarray(image, dtype=np.uint8)


def _native(payload: bytes) -> tuple[FloatArray, float]:
    with h5py.File(io.BytesIO(payload), "r") as file:
        ttt, lon = file["TTT"], file["longitude"]
        if not isinstance(ttt, h5py.Dataset) or not isinstance(lon, h5py.Dataset):
            raise ValueError("missing native datasets")
        values = np.asarray(cast(ArrayLike, ttt[:]), dtype=np.float64)
        axis = np.asarray(cast(ArrayLike, lon[:]), dtype=np.float64)
        if values.shape != GRID_SHAPE or axis.shape != (GRID_SHAPE[0],):
            raise ValueError("native raster shape mismatch")
        return values, float(axis[0])


def _pixels(
    player: Path,
    raw: Path,
    receipt: dict[str, str],
    path: str,
    longitude: FloatArray,
    latitude: FloatArray,
) -> dict[str, str | int]:
    eid = receipt["event_id"]
    native = checked_bytes(raw, receipt["grid_file"], receipt["grid_sha256"], int(receipt["size"]))
    values, west = _native(native)
    png_name = f"{eid}.png"
    png_path = player / png_name
    if png_path.resolve() != player.resolve() / png_name:
        raise ValueError(f"{eid}: redirected PNG")
    payload = png_path.read_bytes()
    png = _image(payload)
    valid = np.isfinite(longitude) & np.isfinite(latitude) & (np.abs(latitude) <= 77.6)
    ix = np.full(png.shape, -1, dtype=np.intp)
    iy = np.full_like(ix, -1)
    ix[valid] = np.rint((longitude[valid] - west) * (1 / STEP)).astype(np.intp) % GRID_SHAPE[0]
    iy[valid] = np.rint((latitude[valid] + 77.6) * (1 / STEP)).astype(np.intp)
    native_count, isolated_count, mapped = reconcile_zeros(values, ix, iy, png)
    coverage = land_footprints(path, [(r, c) for r, c, _, _, _ in mapped])
    pairs = list(zip(mapped, coverage, strict=True))
    isolated = [((r, c, x, y), cover) for (r, c, x, y, iso), cover in pairs if iso]
    sampled_cells = {(x, y) for (_, _, x, y), _ in isolated}
    exposed_cells = {(x, y) for (_, _, x, y), cover in isolated if cover != "covered"}
    return dict(
        event_id=eid,
        grid_sha256=receipt["grid_sha256"],
        player_sha256=PLAYER_SHA,
        land_sha256=LAND,
        png_file=png_name,
        png_sha256=sha256(payload).hexdigest(),
        decoded_png_bytes_checked=png.size,
        native_exact_zero_cells=native_count,
        native_isolated_zero_cells=isolated_count,
        sampled_native_zero_cells=len({(x, y) for _, _, x, y, _ in mapped}),
        sampled_native_isolated_zero_cells=len(sampled_cells),
        unsampled_native_isolated_zero_cells=isolated_count - len(sampled_cells),
        zero_pixels=len(mapped),
        zero_pixels_land_covered=coverage.count("covered"),
        zero_pixels_land_partial=coverage.count("partial"),
        zero_pixels_land_clear=coverage.count("clear"),
        isolated_zero_pixels=len(isolated),
        isolated_zero_pixels_land_covered=sum(cover == "covered" for _, cover in isolated),
        isolated_zero_pixels_land_partial=sum(cover == "partial" for _, cover in isolated),
        isolated_zero_pixels_land_clear=sum(cover == "clear" for _, cover in isolated),
        potentially_visible_native_isolated_zero_cells=len(exposed_cells),
        zero_pixel_map_row_col_native_lon_lat_isolated_land=json.dumps(
            [[*sample, cover] for sample, cover in pairs], separators=(",", ":")
        ),
    )


def audit(root: Path, player: Path, raw: Path, output: Path) -> None:
    """Audit the retained corpus, using its actual player HTML and 33 PNGs."""
    html = checked_bytes(player, "index.html", PLAYER_SHA).decode("utf-8")
    land = checked_bytes(root, LAND_PATH, LAND).decode("utf-8").strip()
    match = re.search(r"const events=(.*?), land=new Path2D\((.*?)\);", html)
    if match is None or json.loads(match[2]) != land:
        raise ValueError("player land path does not match pinned asset")
    events = cast(list[dict[str, object]], json.loads(match[1]))
    manifest = checked_bytes(root, MANIFEST, MANIFEST_SHA).decode("utf-8")
    receipts = [
        r for r in csv.DictReader(io.StringIO(manifest)) if r["status"] == "native_research_only"
    ]
    ids = [r["event_id"] for r in receipts]
    if len(set(ids)) != 33 or ids != [e["id"] for e in events]:
        raise ValueError("player event index does not match pinned native cohort")
    longitude, latitude = pixel_centres()
    rows = [_pixels(player, raw, row, land, longitude, latitude) for row in receipts]
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    """Run the retained research-player pixel audit without touching the player files."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--player", type=Path, default=ROOT / "data/interim/tsusy-player")
    parser.add_argument("--raw", type=Path, default=RAW)
    parser.add_argument("--output", type=Path, default=STORY / "tsusy-validation-v1/pixels.csv")
    args = parser.parse_args()
    audit(ROOT, args.player, args.raw, args.output)


if __name__ == "__main__":
    main()
