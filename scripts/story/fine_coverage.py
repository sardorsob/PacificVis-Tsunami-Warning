"""Matched fine-grid diagnostics for the 37 events with complete standard suites."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

import numpy as np

from analysis.story.bathymetry import load_bathymetry, source_cell
from analysis.story.grid_scale import WET
from analysis.story.historical_relief import load_etopo
from scripts.story.build_grid_alternatives import Measured, comparison, sample_probes, solve_fine
from scripts.story.build_grid_bathymetry import inputs, read_field
from scripts.story.export_grid_pairs import sample_display
from scripts.story.fine_relief import FINE_PIN, load_fine
from scripts.story.grid_scenarios import (
    _cell,  # pyright: ignore[reportPrivateUsage]
    _states,  # pyright: ignore[reportPrivateUsage]
)
from scripts.story.preview_tsusy import pixel_centres
from scripts.story.retain_travel import ROOT

LOCAL = ROOT / "data/interim/fine-coverage-v1"


def build(folder: Path, part: int, parts: int) -> None:
    if (
        not 0 <= part < parts <= 37
        or not folder.resolve().is_relative_to(LOCAL)
        or folder.resolve() != folder.absolute()
    ):
        raise ValueError("Choose an isolated local output and valid partition")
    cases, fields = inputs()
    grids = {"etopo": load_etopo(ROOT), "gebco": load_bathymetry(ROOT, 6), "gebco2": load_fine()}
    if not all(
        np.array_equal(getattr(grids["etopo"], k), getattr(grids["gebco2"], k))
        for k in ("lon", "lat")
    ):
        raise ValueError("Registration differs")
    masks = {k: _states(g) for k, g in grids.items()}
    lon, lat = pixel_centres()
    outside = ~(np.isfinite(lon) & np.isfinite(lat))
    folder.mkdir(parents=True, exist_ok=True)
    for eid in sorted(cases)[part::parts]:
        event = cases[eid].event
        measured: dict[str, Measured] = {}
        for key, g in grids.items():
            cell = source_cell(g, event["longitude"], event["latitude"])
            if key == "gebco2":
                field = solve_fine(g, cell)
                pin = sha256(memoryview(field)).hexdigest()
            else:
                field = read_field(fields[eid, key], masks[key] == WET, cell)
                pin = fields[eid, key][1]
            measured[key] = Measured(
                sample_display(g, field, masks[key], lon, lat),
                sample_probes(g, field),
                pin,
                _cell(g, *cell),
            )
            del field
        payload, stats = comparison("fine", measured, outside)
        if stats["both_finite_count"] != 42445 or not stats["display_valid"]:
            raise ValueError("Unexpected fine support")
        item = dict(
            id=eid,
            origin_utc=event["origin_time_utc"],
            gebco2_manifest=FINE_PIN,
            fields={k: dict(seed=v.seed, sha256=v.pin) for k, v in measured.items()},
            sha256=sha256(payload).hexdigest(),
            coverage=stats,
        )
        with (folder / f"{eid}.fine.bin").open("xb") as f:
            f.write(payload)
        with (folder / f"{eid}.json").open("x") as handle:
            handle.write(json.dumps(item, sort_keys=True, allow_nan=False) + "\n")
        print(eid, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=LOCAL / "first")
    parser.add_argument("--part", type=int, default=0)
    parser.add_argument("--parts", type=int, default=1)
    args = parser.parse_args()
    build(args.out, args.part, args.parts)
