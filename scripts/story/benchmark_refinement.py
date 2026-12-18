"""Compare D8 and FMM at 10′ and 6′ against the fixed CE8 published contours.

Model concordance only. Debug and evaluation controls are run separately.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from hashlib import sha256
from io import StringIO
from math import isclose
from pathlib import Path
from typing import Literal, cast

import numpy as np
from numpy.typing import NDArray

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from analysis.story.bathymetry import (  # noqa: E402
    EARTH_RADIUS_M,
    GRAVITY_M_S2,
    REFINEMENT_HASH,
    SOURCE_HASHES,
    load_bathymetry,
)
from scripts.story import benchmark_bathymetry as ce8  # noqa: E402

type Method = Literal["d8", "fmm"]
type Configuration = tuple[int, Method]
type Bools = NDArray[np.bool_]
RESOLUTIONS = (10, 6)
METHODS: tuple[Method, ...] = ("d8", "fmm")
CONFIGURATIONS: tuple[Configuration, ...] = tuple((r, m) for r in RESOLUTIONS for m in METHODS)
REGION = (130, 150, -20, -10)
REGIONAL_HOUR = 30
PARITY_TOLERANCE = 1e-6
REFERENCE = Path("artifacts/eda/story/coverage-expansion-v1")
REFERENCE_HASHES = {
    "debug": {
        "event-hour.csv": "743dd3d613e76d2991423b75362b083fa193bfdeaff5c975049bec4f9202776d",
        "event-summary.csv": "4aef74790352f883afa638e6ac4ade9559a0eeab3c08ba6818a71a3d04ca678e",
    },
    "evaluation": {
        "event-hour.csv": "6c44d55f28f1a6f9b13c3da9699f10488164c55a855b714fa3f06772d1e77392",
        "event-summary.csv": "198e7c63985ad2e34e2eaff68aa73f32fa88f7694d2001067d29b242c5558ccd",
    },
}


@dataclass(frozen=True)
class SampledResult:
    """Retain only line-sampled times and coverage inputs, not the time field."""

    arrival_min: ce8.Floats
    target_dry: Bools
    source_dry: bool


def summarize_control(
    control: ce8.Control,
    results: dict[Configuration, SampledResult],
) -> tuple[list[ce8.Row], list[ce8.Row], list[ce8.Row]]:
    """Return hourly, event-pooled, and predeclared 30-hour regional tables."""
    if results.keys() != set(CONFIGURATIONS):
        raise ValueError("Expected all four solver-resolution configurations")
    hours = control.hour
    samples = control.samples
    lengths = samples.length_m
    all_samples = np.ones(len(hours), dtype=bool)
    wet_results = {key: np.isfinite(result.arrival_min) for key, result in results.items()}
    common = np.logical_and.reduce(list(wet_results.values()))
    west, east, south, north = REGION
    lon = (samples.lon + 180) % 360 - 180
    region = (lon >= west) & (lon < east) & (samples.lat >= south) & (samples.lat < north)
    hourly: list[ce8.Row] = []
    event: list[ce8.Row] = []
    regional: list[ce8.Row] = []
    slices = [
        *((hourly, hour, hours == hour) for hour in ce8.HOURS),
        (event, None, all_samples),
        (regional, REGIONAL_HOUR, (hours == REGIONAL_HOUR) & region),
    ]
    for (resolution, method), result in results.items():
        finite = wet_results[resolution, method]
        if np.any(finite & (result.target_dry | result.source_dry)):
            raise ValueError("Solver returned a finite result on dry source or target support")
        residual = result.arrival_min - 60 * hours
        # Disjoint bookkeeping: target non-wet first, then unseeded wet targets,
        # then wet targets that a seeded solver cannot reach.
        not_target_dry = ~result.target_dry
        reasons = {
            "target_dry": result.target_dry,
            "source_dry": not_target_dry & result.source_dry,
            "disconnected": not_target_dry & (not result.source_dry) & ~finite,
        }
        for output, hour, select in slices:
            for name, included in (("individual", finite), ("common", common)):
                stats = ce8.residual_stats(residual[select], lengths[select], included[select])
                if hour is not None and hour not in control.available_hours:
                    status = "missing_hour"
                elif not stats["sample_count_total"]:
                    status = (
                        "no_samples_in_region" if output is regional else "zero_length_geometry"
                    )
                else:
                    status = (
                        "finite_support" if stats["sample_count_valid"] else "no_finite_support"
                    )
                row: ce8.Row = dict(
                    event_id=control.event_id,
                    resolution_arcmin=resolution,
                    method=method,
                    support=name,
                    coverage_status=status,
                    **stats,
                )
                if hour is None:
                    row["hours_with_geometry"] = len(control.available_hours)
                else:
                    row["hour"] = hour
                if output is regional:
                    row.update(west_deg=west, east_deg=east, south_deg=south, north_deg=north)
                exclusions = finite & ~included
                for reason, mask in (*reasons.items(), ("excluded_by_common", exclusions)):
                    rejected = select & mask
                    row[f"sample_count_{reason}"] = int(np.count_nonzero(rejected))
                    row[f"length_km_{reason}"] = float(lengths[rejected].sum() / 1000)
                output.append(row)
    return hourly, event, regional


def verify_parity(actual: list[ce8.Row], reference: list[dict[str, str]]) -> None:
    """Require 10′ D8 individual support to reproduce the pinned CE8 row set."""
    new = [
        row
        for row in actual
        if (row["resolution_arcmin"], row["method"], row["support"]) == (10, "d8", "individual")
    ]
    old = [
        row
        for row in reference
        if (row["method"], row["support"]) == ("bathymetry_10arcmin", "individual")
    ]
    by_key = {(str(row["event_id"]), str(row.get("hour", ""))): row for row in new}
    expected = {(row["event_id"], row.get("hour", "")): row for row in old}
    if (
        not expected
        or len(new) != len(by_key)
        or len(old) != len(expected)
        or by_key.keys() != expected.keys()
    ):
        raise ValueError("CE8 parity failed: different event/hour row identities")
    for identity, prior in expected.items():
        candidate = by_key[identity]
        for field in ("sample_count_total", "sample_count_valid", "hours_with_geometry"):
            if field in prior and str(candidate.get(field)) != prior[field]:
                raise ValueError(f"CE8 parity failed: {identity} {field}")
        for field in (
            "length_km_total",
            "length_km_valid",
            "signed_mean_min",
            "mae_min",
            "p90_absolute_min",
        ):
            now = candidate[field]
            before = prior[field]
            same = (now is None and before == "NA") or (
                isinstance(now, (float, int))
                and before != "NA"
                and isclose(float(now), float(before), rel_tol=0, abs_tol=PARITY_TOLERANCE)
            )
            if not same:
                raise ValueError(f"CE8 parity failed: {identity} {field}: {now} versus {before}")


def compare_controls(
    controls: list[ce8.Control],
    grid_root: Path,
) -> tuple[dict[str, dict[Configuration, SampledResult]], list[ce8.Row]]:
    """Solve the four methods sequentially using the unshifted app epicenters."""
    from analysis.story.fast_marching import solve

    predictions: dict[str, dict[Configuration, SampledResult]] = {c.event_id: {} for c in controls}
    sources: list[ce8.Row] = []
    for resolution in RESOLUTIONS:
        grid = load_bathymetry(grid_root, resolution)
        wet = np.isfinite(grid.elevation_m) & (grid.elevation_m < 0)
        for control in controls:
            metadata, central, _ = ce8.source_setup(grid, wet, control, resolution)
            sources.append(
                {key: value for key, value in metadata.items() if not key.startswith("north_")}
            )
            row, col = cast(int, metadata["central_row"]), cast(int, metadata["central_col"])
            y, x = ce8.containing_pixels(grid, control.samples.lon, control.samples.lat)
            target_dry = ~wet[y, x]
            for method in METHODS:
                if central is None or not len(y):
                    minutes: ce8.Floats = np.full(len(y), np.inf)
                else:
                    arrival = solve(grid, row, col, method)
                    minutes = arrival[y, x] / 60
                    del arrival
                predictions[control.event_id][resolution, method] = SampledResult(
                    minutes,
                    target_dry,
                    central is None,
                )
        del grid, wet
    return predictions, sources


def run(source_root: Path, grid_root: Path, output_dir: Path, group: str) -> None:
    """Export only after native input, support and baseline parity checks pass."""
    if output_dir.exists() and (not output_dir.is_dir() or any(output_dir.iterdir())):
        raise ValueError(f"Output must be a new or empty directory: {output_dir}")
    references: dict[str, list[dict[str, str]]] = {}
    for name, digest in REFERENCE_HASHES[group].items():
        payload = (grid_root / REFERENCE / group / name).read_bytes()
        if sha256(payload).hexdigest() != digest:
            raise ValueError(f"CE8 parity reference SHA-256 mismatch: {group}/{name}")
        references[name] = list(csv.DictReader(StringIO(payload.decode("utf-8"))))

    events_path = grid_root / ce8.EVENTS
    controls = ce8.load_controls(source_root, events_path, group)
    predictions, sources = compare_controls(controls, grid_root)
    hourly: list[ce8.Row] = []
    summaries: list[ce8.Row] = []
    regional: list[ce8.Row] = []
    for control in controls:
        by_hour, event, region = summarize_control(control, predictions[control.event_id])
        hourly.extend(by_hour)
        summaries.extend(event)
        regional.extend(region)
    verify_parity(hourly, references["event-hour.csv"])
    verify_parity(summaries, references["event-summary.csv"])

    outputs = {
        "event-hour.csv": hourly,
        "event-summary.csv": summaries,
        "regional-30h.csv": regional,
        "sources.csv": sources,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in outputs.items():
        ce8.write_table(output_dir / name, rows)
    input_paths = (events_path, source_root / ce8.NATIVE / "manifest.json")
    manifest = dict(
        comparison="published NOAA model concordance; not observational or operational validation",
        group=group,
        split=ce8.CONTROL_GROUPS,
        hours=list(ce8.HOURS),
        regional_hour=REGIONAL_HOUR,
        region_west_east_south_north_deg=REGION,
        region_convention="west and south inclusive; east and north exclusive",
        maximum_subsegment_m=ce8.MAX_SEGMENT_M,
        sampling="WGS84 geodesic approximation; native datum unverified; midpoint pixel lookup",
        support="common requires finite times for both algorithms at both resolutions",
        coverage="disjoint: dry or NoData target, dry or NoData source, disconnected wet target",
        residual="model minus published minutes; all statistics weighted by subsegment length",
        radius_m=EARTH_RADIUS_M,
        gravity_m_s2=GRAVITY_M_S2,
        input_sha256={path.name: sha256(path.read_bytes()).hexdigest() for path in input_paths},
        grids_sha256={
            "earth_gebco_10m_p.grd": SOURCE_HASHES[10],
            "earth_gebco_06m_p.grd": REFINEMENT_HASH,
        },
        ce8_parity=dict(
            passed=True, abs_tolerance=PARITY_TOLERANCE, sha256=REFERENCE_HASHES[group]
        ),
        outputs={
            name: dict(rows=len(rows), sha256=sha256((output_dir / name).read_bytes()).hexdigest())
            for name, rows in outputs.items()
        },
    )
    with (output_dir / "manifest.json").open("x", encoding="utf-8") as file:
        json.dump(manifest, file, indent=2)
        file.write("\n")


def main() -> None:
    """Run one frozen split against the worktree's pinned GEBCO inputs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--group", choices=ce8.CONTROL_GROUPS, required=True)
    args = parser.parse_args()
    run(args.source_root, ROOT, args.output_dir, args.group)
    print(f"Wrote {args.group} refinement concordance results after CE8 parity → {args.output_dir}")


if __name__ == "__main__":
    main()
