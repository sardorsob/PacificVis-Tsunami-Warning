"""Localize 30-hour model differences for the fixed Samoa and Santa Cruz controls."""

from __future__ import annotations

import argparse
import csv
import sys
from math import fsum, isclose
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts.story import benchmark_bathymetry as benchmark  # noqa: E402

EVENT_IDS = ("usp000h1ys", "usc000f1s0")
HOUR = 30
METHOD = "bathymetry_10arcmin"
BIN_WIDTH = 10
REFERENCE = ROOT / "artifacts/eda/story/coverage-expansion-v1/evaluation/event-hour.csv"


def regional_rows(
    control: benchmark.Control,
    prediction: benchmark.Prediction,
) -> list[benchmark.Row]:
    """Evaluate 10° floor bins on the same finite five-method support as the benchmark."""
    common = np.logical_and.reduce([np.isfinite(values) for values in prediction.central.values()])
    selected = common & (control.hour == HOUR)
    lon = (control.samples.lon[selected] + 180) % 360 - 180
    lat = control.samples.lat[selected]
    west = np.floor(lon / BIN_WIDTH).astype(int) * BIN_WIDTH
    south = np.minimum(np.floor(lat / BIN_WIDTH).astype(int) * BIN_WIDTH, 90 - BIN_WIDTH)
    length_km = control.samples.length_m[selected] / 1000
    residual = prediction.central[METHOD][selected] - 60 * HOUR
    rows: list[benchmark.Row] = []
    for x, y in np.unique(np.column_stack((west, south)), axis=0):
        in_bin = (west == x) & (south == y)
        weights = length_km[in_bin]
        error = residual[in_bin]
        rows.append(
            dict(
                event_id=control.event_id,
                hour=HOUR,
                method=METHOD,
                support="common",
                west_deg=int(x),
                south_deg=int(y),
                sample_count=len(weights),
                length_km=float(weights.sum()),
                signed_mean_min=float(np.average(error, weights=weights)),
                mae_min=float(np.average(np.abs(error), weights=weights)),
            )
        )
    return rows


def verify_rollup(rows: list[benchmark.Row], reference_path: Path) -> None:
    """Require each regional rollup to reproduce the saved event-hour row."""
    with reference_path.open(encoding="utf-8", newline="") as file:
        references = {
            row["event_id"]: row
            for row in csv.DictReader(file)
            if row["hour"] == str(HOUR) and row["method"] == METHOD and row["support"] == "common"
        }
    for event_id in EVENT_IDS:
        bins = [row for row in rows if row["event_id"] == event_id]
        target = references[event_id]
        weights = [float(str(row["length_km"])) for row in bins]
        length = fsum(weights)
        if not bins or (
            sum(int(str(row["sample_count"])) for row in bins) != int(target["sample_count_valid"])
            or not isclose(length, float(target["length_km_valid"]), rel_tol=1e-12)
        ):
            raise ValueError(
                f"Regional coverage does not reproduce event-hour evaluation: {event_id}"
            )
        for metric in ("signed_mean_min", "mae_min"):
            rollup = (
                fsum(
                    weight * float(str(row[metric]))
                    for weight, row in zip(weights, bins, strict=True)
                )
                / length
            )
            if not isclose(rollup, float(target[metric]), rel_tol=1e-12, abs_tol=1e-10):
                raise ValueError(f"Regional {metric} does not reproduce event-hour row: {event_id}")


def main() -> None:
    """Export one fixed descriptive slice without overwriting benchmark outputs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("--output must be a new CSV path")
    controls = [
        control
        for control in benchmark.load_controls(
            args.source_root, ROOT / benchmark.EVENTS, "evaluation"
        )
        if control.event_id in EVENT_IDS
    ]
    predictions, _ = benchmark.compare_controls(controls, ROOT)
    rows = [row for c in controls for row in regional_rows(c, predictions[c.event_id])]
    verify_rollup(rows, REFERENCE)
    benchmark.write_table(args.output, rows)
    print(f"Verified 30-hour regional rollups against evaluation → {args.output}")


if __name__ == "__main__":
    main()
