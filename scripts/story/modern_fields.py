"""Solve independent modern scenarios and verify periodic reachability before sampling."""

import json
import sys
from typing import Any

import numpy as np

from analysis.story.bathymetry import load_bathymetry, source_cell
from analysis.story.fast_marching import solve
from analysis.story.grid_scale import WET, coarsen
from analysis.story.historical_relief import load_etopo
from scripts.story.coastal_scale import coarsen_four
from scripts.story.export_grid_pairs import sample_display
from scripts.story.fine_relief import load_fine
from scripts.story.grid_scenarios import _states, north_seed  # pyright: ignore[reportPrivateUsage]
from scripts.story.modern_catalog import CACHE, ROOT, catalog
from scripts.story.preview_tsusy import pixel_centres
from scripts.story.retain_travel import check_field, digest
from scripts.story.torres_depth_test import source_component


def generate(name: str, only: list[str], *, audit: bool = False, preview: bool = False) -> None:
    if name == "coastal":
        grid, states = coarsen_four(load_etopo(ROOT))
    elif name == "scale":
        grid, states = coarsen(load_etopo(ROOT))
    else:
        grid = {
            "native": lambda: load_etopo(ROOT),
            "north": lambda: load_etopo(ROOT),
            "fine": load_fine,
            "gebco": lambda: load_bathymetry(ROOT, 6),
        }[name]()
        states = _states(grid)
    ocean = source_component(grid.elevation_m, source_cell(grid, -160, 0))
    lon, lat = pixel_centres()
    CACHE.mkdir(exist_ok=True, parents=True)
    for row in sorted(catalog(), key=lambda r: -float(r["mag"])):
        eid = row["id"]
        if only and eid not in only:
            continue
        dest = CACHE / f"{eid}-{name}.npz"
        record: dict[str, Any] = dict(event=eid, grid=name)
        reason = ""
        try:
            seed = source_cell(grid, float(row["longitude"]), float(row["latitude"]))
        except ValueError as err:
            if "dry or NoData" not in str(err):
                raise
            seed = None
            reason = "dry_or_nodata"
        if seed is not None and name == "north":
            seed, reason = north_seed(grid, seed)
        if seed is not None and not ocean[seed]:
            seed = None
            reason = "disconnected"
        record["seed"] = seed
        if seed is None:
            if dest.exists():
                raise ValueError(f"Stale field for rejected case {dest.name}")
            print(json.dumps(dict(record, reason=reason)), flush=True)
            continue
        if preview:
            print(json.dumps(record), flush=True)
            continue
        if audit:
            with np.load(dest, allow_pickle=False) as data:
                if not np.array_equal(data["seed"], seed) or data["seconds"].shape != lon.shape:
                    raise ValueError(f"Changed registration {dest.name}")
            print(json.dumps(dict(record, sha256=digest(dest))), flush=True)
            continue
        if dest.exists():
            raise FileExistsError(dest)
        field = solve(grid, *seed, "fmm", periodic=True)
        check_field(field, states == WET, *seed)
        if not np.array_equal(np.isfinite(field), ocean):
            raise ValueError("Reachability mismatch")
        sample = sample_display(grid, field, states, lon, lat)
        del field
        np.savez(dest, seconds=sample.seconds, state=sample.state, depth=sample.depth, seed=seed)
        print(json.dumps(dict(file=dest.name, sha256=digest(dest))), flush=True)


if __name__ == "__main__":
    generate(
        sys.argv[1],
        [a for a in sys.argv[2:] if not a.startswith("--")],
        audit="--audit" in sys.argv,
        preview="--preview" in sys.argv,
    )
