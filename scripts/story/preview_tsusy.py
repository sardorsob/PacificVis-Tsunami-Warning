"""Build isolated local research rasters, never atlas layers or public data."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any

import h5py  # pyright: ignore[reportMissingTypeStubs]
import numpy as np
from numpy.typing import NDArray
from PIL import Image
from pyproj import Transformer

from analysis.story.atlas import DISPLAY_CRS
from scripts.story.screen_tsusy import PIN, RAW, ROOT, STORY

Grid = NDArray[np.float64]
WIDTH, HEIGHT = 1720, 850
LAND = "79ef8b74db6bb094104ec68720fa4b71fb0a852876699e37058ef1bc3fa50cbb"


def encode(values: Grid) -> NDArray[np.uint8]:
    """Ceil to tenths, reserving 255 for missing. Do not reveal earlier than source."""
    ok = np.isfinite(values) & (values >= 0)
    if np.any(values[ok] > 25):
        raise ValueError("outside reviewed range")
    return np.where(ok, np.ceil(values * 10), 255).astype(np.uint8)


def project(grid: Grid, west: float, lon: Grid, lat: Grid) -> NDArray[np.uint8]:
    """Nearest cell on each grid's own periodic longitude axis. No gap filling."""
    if grid.shape != (2700, 1165):
        raise ValueError("expected lon,lat")
    ok = np.isfinite(lon) & np.isfinite(lat) & (np.abs(lat) <= 77.6)
    x = np.rint((lon[ok] - west) * 7.5).astype(int) % 2700
    y = np.rint((lat[ok] + 77.6) * 7.5).astype(int)
    result = np.full(lon.shape, 255, dtype=np.uint8)
    result[ok] = encode(grid[x, y])
    return result


def verified(path: Path, digest: str) -> bytes:
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"changed input: {path.name}")
    return data


def pixel_centres() -> tuple[Grid, Grid]:
    """Reject inverse coordinates that wrap across Equal Earth's curved edge."""
    iy, ix = np.indices((HEIGHT, WIDTH))
    x, y = (ix + 0.5 - WIDTH / 2) * 20000, (HEIGHT / 2 - iy - 0.5) * 20000
    inv = Transformer.from_crs(DISPLAY_CRS, "EPSG:4326", always_xy=True)
    lon, lat = inv.transform(x, y)
    check_x, check_y = inv.transform(lon, lat, direction="INVERSE")
    ok = (np.abs(check_x - x) < 1) & (np.abs(check_y - y) < 1)
    return np.where(ok, lon, np.nan), np.where(ok, lat, np.nan)


def build(out: Path) -> None:
    template = Path(__file__).with_name("tsusy_player.html").read_text()
    land = verified(ROOT / "app/src/demos/story/land-110m.svgpath", LAND).decode().strip()
    cohort = verified(STORY / "replay-coverage-v1/events.csv", PIN).decode()
    labels = {
        r["event_id"]: r["origin_utc"][:10] + " · " + r["label"]
        for r in csv.DictReader(cohort.splitlines())
    }
    table = STORY / "animation-recovery-v1/native-grids.csv"
    pin = "f2cda572d3a7faa475b53ca61be90997f3ad381d57bca57b70e84d63b45e5ce3"
    rows = list(csv.DictReader(verified(table, pin).decode().splitlines()))
    if [r["event_id"] for r in rows] != list(labels):
        raise ValueError("cohort mismatch")
    out.mkdir(parents=True, exist_ok=False)
    lon, lat = pixel_centres()
    events: list[dict[str, str | int]] = []
    for r in rows:
        if r["status"] != "native_research_only":
            continue
        eid = r["event_id"]
        path = RAW / f"{eid}.nc"
        verified(path, r["grid_sha256"])
        with h5py.File(path, "r") as f:
            source: Any = f
            data = project(source["TTT"][:], float(source["longitude"][0]), lon, lat)
        if not (data != 255).any():
            raise ValueError("empty display")
        Image.fromarray(data).save(out / f"{eid}.png")
        events.append({"id": eid, "label": labels[eid], "max": int(data[data < 255].max())})
    page = template.replace("__LAND__", json.dumps(land)).replace(
        "__EVENTS__", json.dumps(events).replace("<", "\\u003c")
    )
    (out / "index.html").write_text(page)
    print(f"{len(events)} local research rasters")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    build(parser.parse_args().output)
