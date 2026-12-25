"""Historical Peruvian SASZ model. Never map its row numbers into modern CS units."""

import argparse
import json
import tempfile
from pathlib import Path

import numpy as np

from analysis.story.historical_relief import load_etopo
from scripts.story.atico_wave import BOUNDS, SITES
from scripts.story.fine_relief import load_fine
from scripts.story.retain_travel import ROOT, STORY
from scripts.story.sift_wave import SOLVER_SHA256, check_pin, compute, crop

OUT = STORY / "sasz-v1"
PIN = "e2b6cb148ea53ce20e17d8bd8d42dab3802f25a4ab29cd21adf4b95ed5a4a1e1"


def historical_units() -> dict[str, dict[str, float]]:
    check_pin(OUT / "source.json", PIN)
    src = json.loads((OUT / "source.json").read_bytes())
    for key in ("geometry", "weights"):
        record = src[key]
        check_pin(ROOT / "data/raw/sasz-v1" / record["file"], record["sha256"])
    return {
        name: dict(
            longitude=x,
            latitude=y,
            strike=strike,
            dip=dip,
            depth=depth * 1000,
            length=100000.0,
            width=50000.0,
            slip=w,
            mu=4e10,
            rake=90.0,
        )
        for name, (x, y, strike, dip, depth, w) in src["rows"].items()
    }


def run(solver: Path, output: Path) -> None:
    check_pin(solver, SOLVER_SHA256)
    units = historical_units()
    slips = {k: v["slip"] for k, v in units.items()}
    base = crop(load_etopo(ROOT), BOUNDS)
    for variant in ("resolution", "product", "time"):
        grid = crop(load_fine(), BOUNDS) if variant == "product" else base
        if not np.array_equal(base.lon, grid.lon) or not np.array_equal(base.lat, grid.lat):
            raise ValueError("Different grid axes")
        stem = "sasz" if variant == "resolution" else "sasz-" + variant
        if any((output / f"{stem}.{ext}").exists() for ext in ("csv", "json")):
            raise FileExistsError("Use an empty SASZ run folder")
        with tempfile.TemporaryDirectory(prefix="saszwave-") as folder:
            compute(
                Path(folder),
                "sasz",
                solver.resolve(),
                output,
                grid,
                list(units.values()),
                BOUNDS,
                list(SITES.values()),
                variant,
                stem,
                slips,
                PIN,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--solver", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    run(args.solver, args.output)
