"""Regional GeoClaw experiments with aligned five-minute model snapshots."""

import argparse
from pathlib import Path

from analysis.story.historical_relief import load_etopo
from scripts.story import sift_wave as wave
from scripts.story.fine_relief import load_fine
from scripts.story.retain_travel import ROOT, STORY
from scripts.story.tocopilla_long import CANDIDATES

BASE = ROOT / "data/interim/regional-wave-v1"
OUT = STORY / "regional-wave-v1"
# Solver extent, display extent, duration in minutes, extra numerical probes.
type Extent = tuple[int, int, int, int]
CASES: dict[str, tuple[Extent, Extent, int, list[tuple[float, float]]]] = {
    "haida": (
        (200, 259, 31, 67),
        (222, 234, 45, 54),
        90,
        [(231.22, 45.8525), (230.37317, 48.76861)],
    ),
    "tocopilla": ((272, 302, -33, -8), (283, 291, -23, -18), 60, CANDIDATES),
    "hojancha": ((261, 287, -3, 22), (271, 278, 6, 12), 45, []),
}
IDS = {"haida": "usp000juhz", "tocopilla": "usp000fshy", "hojancha": "usp000jrsw"}


# Longer probe-only experiments. Coordinates from the recovered NOAA pressure records.
STATIONS: dict[str, tuple[Extent, int, tuple[float, float]]] = {
    "hojancha": ((249, 291, -14, 25), 100, (269.1619, 5.0053)),
    "haida": ((203, 259, 23, 62), 120, (231.1864, 42.6639)),
    "tocopilla": ((245, 304, -45, 10), 150, (273.6081, -17.9719)),
}


def run(
    case: str,
    variant: str,
    solver: Path,
    folder: Path = BASE,
    out: Path = OUT,
    *,
    station: bool = False,
) -> None:
    wave.check_pin(solver, wave.SOLVER_SHA256)
    bounds, _, duration, extra = CASES[case]
    if station:
        bounds, duration, point = STATIONS[case]
        extra = [point]
        folder = folder.parent / "regional-probes-v1"
        out = out.parent / "regional-probes-v1"
        out.mkdir(exist_ok=True, parents=True)
    slips, _, probes = wave.SCENARIOS[case]
    units = wave.rectangles(ROOT / wave.CATALOG, slips)
    grid = wave.crop(
        load_fine() if variant in {"product", "product-time"} else load_etopo(ROOT), bounds
    )
    stem = f"{case}-{variant}"
    if any((out / f"{stem}.{ext}").exists() for ext in ("csv", "json")):
        raise FileExistsError(stem)
    work = folder / stem
    work.mkdir(parents=True)
    wave.compute(
        work,
        case,
        solver.resolve(),
        out,
        grid,
        units,
        bounds,
        probes + extra,
        variant,
        stem,
        slips,
        wave.CATALOG_SHA256,
        horizon=duration * 60,
        regional_mesh=6 if variant == "mesh" else 4,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--solver", type=Path, required=True)
    parser.add_argument("case", choices=CASES)
    parser.add_argument("variant", choices=("baseline", "product", "time", "mesh", "product-time"))
    parser.add_argument("--station", action="store_true")
    args = parser.parse_args()
    run(args.case, args.variant, args.solver, station=args.station)
