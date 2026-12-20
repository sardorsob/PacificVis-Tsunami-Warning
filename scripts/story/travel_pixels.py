"""Project two pinned elapsed-time estimates onto the existing Equal Earth atlas."""

import argparse
import csv
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from analysis.story.bathymetry import BathymetryGrid, FloatArray
from scripts.story.benchmark_bathymetry import Row, coastal_pixels, containing_pixels, write_table
from scripts.story.preview_tsusy import pixel_centres, verified
from scripts.story.retain_travel import FIELDS, STORY, cohort, digest

PIN = "c00abed968f799a689e366937a6157659bf7419e2c5faca970a7f76e4346dc8a"
MASK = 255
LATER = 181  # both grids use 10-minute steps through 30h; 181 is beyond playback
type Mask = NDArray[np.bool_]


def encode(a: FloatArray, b: FloatArray, coast: Mask) -> tuple[NDArray[np.uint8], Row]:
    """R/G = first playback steps reaching each ordered bound, not wave amplitude."""
    common = np.isfinite(a) & np.isfinite(b)
    safe = common & ~coast
    spread = np.full(a.shape, np.inf)
    spread[safe] = np.abs(a[safe] - b[safe])
    stats: Row = dict(common=int(common.sum()), open_water=int(safe.sum()))
    for minutes in (30, 60, 120):
        stats[f"shown_{minutes}m"] = int((spread <= minutes * 60).sum())
    show = spread <= 3600
    rgb = np.zeros((*a.shape, 3), dtype=np.uint8)
    rgb[..., :2] = MASK
    for channel, bound in enumerate((np.minimum(a, b), np.maximum(a, b))):
        rgb[..., channel][show] = np.minimum(LATER, np.ceil(bound[show] / 600)).astype(np.uint8)
    stats["both_by_30h"] = int((rgb[..., 1] < LATER).sum())
    return rgb, stats


def build(fields: Path, out: Path) -> None:
    manifest = verified(STORY / "travel-time-v1/fields.csv", PIN)
    pins = {(r["event_id"], r["grid"]): r for r in csv.DictReader(manifest.decode().splitlines())}
    out.mkdir(exist_ok=False, parents=True)
    lon, lat = pixel_centres()
    valid = np.isfinite(lon) & np.isfinite(lat)
    coast = np.zeros(valid.sum(), dtype=bool)
    indices: dict[str, tuple[NDArray[np.int64], NDArray[np.int64]]] = {}
    events = cohort()
    for key in ("gebco", "etopo"):
        axes = fields / f"{key}.npz"
        if digest(axes) != pins[next(iter(events)), key]["axes_sha256"]:
            raise ValueError(f"Unverified grid: {key}")
        with np.load(axes, allow_pickle=False) as data:
            wet = data["wet"]
            grid = BathymetryGrid(data["lon"], data["lat"], wet)
            y, x = containing_pixels(grid, lon[valid], lat[valid])
            indices[key] = y, x
            coast |= coastal_pixels(wet, y, x)
    rows: list[Row] = []
    for eid in events:
        samples: dict[str, FloatArray] = {}
        for key, index in indices.items():
            path = fields / f"{eid}-{key}.npy"
            if digest(path) != pins[eid, key]["seconds_sha256"]:
                raise ValueError(f"Unverified field: {eid} {key}")
            samples[key] = np.load(path, mmap_mode="r", allow_pickle=False)[index]
        colors, stats = encode(samples["gebco"], samples["etopo"], coast)
        pixels = np.zeros((*valid.shape, 3), dtype=np.uint8)
        pixels[..., :2] = MASK
        pixels[valid] = colors
        file = out / f"{eid}.png"
        Image.fromarray(pixels).save(file)
        with Image.open(file) as image:
            np.testing.assert_array_equal(np.asarray(image), pixels)
        rows.append(dict(event_id=eid, sha256=digest(file), projected=int(valid.sum()), **stats))
    write_table(out / "pixels.csv", rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fields", type=Path, default=FIELDS)
    parser.add_argument("--out", type=Path, default=FIELDS / "ten-minute")
    options = parser.parse_args()
    build(options.fields, options.out)
