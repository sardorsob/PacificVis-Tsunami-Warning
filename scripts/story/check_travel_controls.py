"""Retrospective NOAA model concordance, not observed-arrival validation."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from analysis.story.bathymetry import haversine_m, load_bathymetry
from analysis.story.fast_marching import solve
from analysis.story.historical_relief import load_etopo
from scripts.story.benchmark_bathymetry import (
    Floats,
    Ints,
    Row,
    coastal_pixels,
    containing_pixels,
    load_controls,
    residual_stats,
)


def summarize_controls(
    hour: Ints,
    length_m: Floats,
    sampled: dict[str, Floats],
    coastal: dict[str, NDArray[np.bool_]],
) -> list[Row]:
    """Compare three methods on own, common finite, and display support.

    Non-wet samples must be represented by NaN. The display rule is a
    sensitivity filter, not a confidence interval; no clock truncation occurs.
    """
    paired = np.isfinite(sampled["gebco"]) & np.isfinite(sampled["etopo"])
    display = paired & ~coastal["gebco"] & ~coastal["etopo"]
    spread = np.full(len(hour), np.inf)
    spread[paired] = np.abs(sampled["gebco"][paired] - sampled["etopo"][paired])
    display &= spread <= 3600
    rows: list[Row] = []
    for hours, subset in [
        ("1-30", (hour >= 1) & (hour <= 30)),
        ("1-6", (hour >= 1) & (hour <= 6)),
        ("7-30", (hour >= 7) & (hour <= 30)),
    ]:
        for method, values in sampled.items():
            for support, mask in [
                ("all", np.isfinite(values)),
                ("paired", paired),
                ("display", display),
            ]:
                rows.append(
                    dict(
                        method=method,
                        support=support,
                        hours=hours,
                        **residual_stats(
                            (values[subset] - hour[subset] * 3600) / 60,
                            length_m[subset],
                            mask[subset],
                        ),
                    )
                )
    return rows


def run(source_root: Path, grid_root: Path, output: Path) -> None:
    if output.exists():
        raise ValueError(f"Refusing to overwrite {output}")
    grids = {"gebco": load_bathymetry(grid_root, 6), "etopo": load_etopo(grid_root)}
    rows: list[Row] = []
    for cohort in ("debug", "evaluation"):
        for control in load_controls(
            source_root, source_root / "app/demo-public/data/events.json", cohort
        ):
            sampled: dict[str, Floats] = {}
            coastal: dict[str, NDArray[np.bool_]] = {}
            states: Row = {}
            for name, grid in grids.items():
                wet = np.isfinite(grid.elevation_m) & (grid.elevation_m < 0)
                y, x = containing_pixels(grid, control.samples.lon, control.samples.lat)
                sy, sx = containing_pixels(
                    grid, np.array([control.source_lon]), np.array([control.source_lat])
                )
                r, c = int(sy[0]), int(sx[0])
                coastal[name] = coastal_pixels(wet, y, x)
                states[f"{name}_source_row"] = r
                states[f"{name}_source_col"] = c
                states[f"{name}_source_elevation_m"] = float(grid.elevation_m[r, c])
                states[f"{name}_status"] = "wet_source" if wet[r, c] else "source_hold"
                if wet[r, c]:
                    field = solve(grid, r, c, "fmm")
                    sampled[name] = np.where(wet[y, x], field[y, x], np.nan)
                    del field
                else:
                    sampled[name] = np.full(len(y), np.nan)
            sampled["great_circle_4000m"] = haversine_m(
                control.source_lon, control.source_lat, control.samples.lon, control.samples.lat
            ) / np.sqrt(9.81 * 4000)
            for row in summarize_controls(control.hour, control.samples.length_m, sampled, coastal):
                rows.append(
                    dict(
                        event_id=control.event_id,
                        cohort=cohort,
                        comparison="calculated_minus_published_not_truth",
                        **states,
                        **row,
                    )
                )
            print(control.event_id, states["gebco_status"], states["etopo_status"], flush=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--grid-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.source_root, args.grid_root, args.output)
