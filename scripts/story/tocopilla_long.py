"""Extended Tocopilla pilot at three unresolved DART 32401 candidate positions."""

import argparse
import tempfile
from pathlib import Path

from analysis.story.historical_relief import load_etopo
from scripts.story import sift_wave as pilot
from scripts.story.fine_relief import load_fine
from scripts.story.retain_travel import ROOT, STORY

OUT = STORY / "tocopilla-long-v1"
BOUNDS = (272, 302, -33, -8)
CANDIDATES = [(285.187, -19.547), (285.180, -19.708), (285.19, -19.58)]
CASE = "tocopilla-long"


def run(solver: Path, out: Path, variant: str) -> None:
    pilot.check_pin(solver, pilot.SOLVER_SHA256)
    slips, _, old = pilot.SCENARIOS["tocopilla"]
    units = pilot.rectangles(ROOT / pilot.CATALOG, slips)
    grid = pilot.crop(load_fine() if variant == "product" else load_etopo(ROOT), BOUNDS)
    name = CASE if variant == "resolution" else f"{CASE}-{variant}"
    if any((out / f"{name}.{ext}").exists() for ext in ("json", "csv")):
        raise FileExistsError(name)
    with tempfile.TemporaryDirectory(prefix="tocopilla-") as folder:
        pilot.compute(
            Path(folder),
            CASE,
            solver.resolve(),
            out,
            grid,
            units,
            BOUNDS,
            old + CANDIDATES,
            variant,
            name,
            slips,
            pilot.CATALOG_SHA256,
            horizon=3660,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--solver", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument(
        "--variant", choices=("resolution", "product", "time"), default="resolution"
    )
    args = parser.parse_args()
    run(args.solver, args.out, args.variant)
