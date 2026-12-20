"""Retain full point-source FMM seconds, never station observations or wave heights."""

import argparse
import csv
import hashlib
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from analysis.story.bathymetry import (
    REFINEMENT_HASH,
    FloatArray,
    haversine_m,
    load_bathymetry,
    source_cell,
)
from analysis.story.fast_marching import solve
from analysis.story.historical_relief import ETOPO_SHA256, load_etopo
from scripts.story import benchmark_bathymetry as ce8
from scripts.story.preview_tsusy import verified
from scripts.story.travel_probes import probe_axes, sample_grid, screening_metrics

ROOT = ce8.ROOT
STORY = ROOT / "artifacts/eda/story"
FIELDS = ROOT / "data/interim/travel-time-v1"
MODELS = "b417abb947a6dcc169971ae21e699c5d27bf51c9be684714bbc4cfc611c060f7"
INVENTORY = "f2cda572d3a7faa475b53ca61be90997f3ad381d57bca57b70e84d63b45e5ce3"


def cohort() -> dict[str, dict[str, str]]:
    inventory = verified(STORY / "animation-recovery-v1/native-grids.csv", INVENTORY)
    wanted = {
        r["event_id"]
        for r in csv.DictReader(inventory.decode().splitlines())
        if r["status"] in {"no_path", "unavailable"}
    }
    models = verified(STORY / "pacific-coverage-v1/models.csv", MODELS)
    rows = {
        r["event_id"]: r
        for r in csv.DictReader(models.decode().splitlines())
        if r["event_id"] in wanted and r["status"] == "complete"
    }
    if len(rows) != 8 or rows.keys() != wanted:
        raise ValueError("Incomplete paired cohort")
    return rows


def check_field(field: FloatArray, wet: NDArray[np.bool_], y: int, x: int) -> None:
    if (
        field.shape != wet.shape
        or field.dtype != np.float64
        or field[y, x] != 0
        or np.count_nonzero(field == 0) != 1
        or np.any(field < 0)
        or np.isnan(field).any()
        or np.any(np.isfinite(field) & ~wet)
    ):
        raise ValueError("Invalid source, land, or elapsed seconds")


def digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def build(grid_root: Path, out: Path) -> None:
    events = cohort()
    out.mkdir(exist_ok=False, parents=True)
    lon, lat, area = probe_axes()
    previous: dict[str, FloatArray] = {}
    receipts: list[ce8.Row] = []
    for key, pin in (("gebco", REFINEMENT_HASH), ("etopo", ETOPO_SHA256)):
        grid = load_bathymetry(grid_root, 6) if key == "gebco" else load_etopo(grid_root)
        wet = np.isfinite(grid.elevation_m) & (grid.elevation_m < 0)
        axes = out / f"{key}.npz"
        np.savez(axes, lon=grid.lon, lat=grid.lat, wet=wet, nodata=np.isnan(grid.elevation_m))
        axis_hash = digest(axes)
        iy, ix, wet_count, wet_area = sample_grid(grid, lon, lat, area)
        for eid, row in events.items():
            x, y = float(row["longitude"]), float(row["latitude"])
            r, c = source_cell(grid, x, y)
            if (r, c) != (int(row[f"{key}_source_row"]), int(row[f"{key}_source_col"])):
                raise ValueError(f"Source registration changed: {eid}")
            path = out / f"{eid}-{key}.npy"
            np.save(path, solve(grid, r, c, "fmm"), allow_pickle=False)
            field = np.load(path, mmap_mode="r", allow_pickle=False)
            check_field(field, wet, r, c)
            samples = field[iy, ix]
            reachable = np.isfinite(samples)
            if (
                wet_count != int(row[f"{key}_wet_count"])
                or reachable.sum() != int(row[f"{key}_reachable_count"])
                or not np.isclose(wet_area, float(row[f"{key}_wet_area_km2"]), rtol=1e-12)
                or not np.isclose(
                    area[reachable].sum(), float(row[f"{key}_reachable_area_km2"]), rtol=1e-12
                )
            ):
                raise ValueError(f"Reachability changed: {eid}")
            if key == "gebco":
                previous[eid] = samples
            else:
                metrics = screening_metrics(previous[eid], samples, area)
                for name, value in metrics.items():
                    if not isinstance(value, (int, float)) or not np.isclose(
                        value, float(row[name]), rtol=1e-12, atol=1e-10
                    ):
                        raise ValueError(f"Frozen diagnostic changed: {eid} {name}")
            receipts.append(
                dict(
                    event_id=eid,
                    grid=key,
                    origin_utc=row["origin_utc"],
                    longitude=x,
                    latitude=y,
                    cell_lon=grid.lon[c].item(),
                    cell_lat=grid.lat[r].item(),
                    offset_m=float(haversine_m(x, y, grid.lon[c], grid.lat[r])),
                    elevation_m=grid.elevation_m[r, c].item(),
                    finite=int(np.isfinite(field).sum()),
                    cells=field.size,
                    grid_sha256=pin,
                    axes_sha256=axis_hash,
                    seconds_sha256=digest(path),
                )
            )
            print(eid, key, receipts[-1]["finite"], flush=True)
            del field
    ce8.write_table(out / "fields.csv", receipts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grid-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=FIELDS)
    args = parser.parse_args()
    build(args.grid_root, args.out)
