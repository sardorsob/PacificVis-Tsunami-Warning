"""Compare two fixed NOAA contour controls for source and Torres routing sensitivity.

Model concordance only; neither historical NOAA settings nor real warning times
are inferred from this comparison.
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
from typing import Literal

import numpy as np
from numpy.typing import NDArray

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from analysis.story.bathymetry import (  # noqa: E402
    REFINEMENT_HASH,
    BathymetryGrid,
    FloatArray,
    haversine_m,
    load_bathymetry,
)
from analysis.story.fast_marching import solve  # noqa: E402
from scripts.story import benchmark_bathymetry as ce8  # noqa: E402
from scripts.story import nested_australia as ce13  # noqa: E402

GEBCO = "gebco_6min"
ETOPO = "etopo2v2c_2min"
type Mode = Literal["baseline", "closure"]
type Variant = tuple[str, str]
type Bools = NDArray[np.bool_]
CE12_REFERENCE = Path("artifacts/eda/story/bathymetry-refinement-v1/evaluation/event-hour.csv")
CE12_SHA = "f61ea46845c38c2b37ce70521076e609dd2c8f1138bf5255c28f3742c9898f6f"
PARITY_TOLERANCE = 1e-6
CLOSURE_TOLERANCE_SECONDS = 1e-5
PACIFIC_BOUNDS = (170, 200, -35, 5)
PACIFIC_HOURS = range(1, 11)


def check_closure(
    native: FloatArray,
    closed: FloatArray,
    *,
    chunk_rows: int = 64,
) -> ce8.Row:
    """Reject opened or faster paths anywhere without copying either global field."""
    if native.ndim != 2 or native.shape != closed.shape or chunk_rows < 1:
        raise ValueError("Closure checks require equally shaped 2-D fields and a positive chunk")
    gained = lost = shared = 0
    max_speedup = 0.0
    for start in range(0, len(native), chunk_rows):
        before = native[start : start + chunk_rows]
        after = closed[start : start + chunk_rows]
        if np.any(np.isnan(before) | (before < 0) | np.isnan(after) | (after < 0)):
            raise ValueError(
                "Invalid global field: expected nonnegative seconds or positive infinity"
            )
        reachable = np.isfinite(before)
        still_reachable = np.isfinite(after)
        paired = reachable & still_reachable
        gained += int(np.count_nonzero(still_reachable & ~reachable))
        lost += int(np.count_nonzero(reachable & ~still_reachable))
        shared += int(np.count_nonzero(paired))
        block_shift = before[paired] - after[paired]
        max_speedup = max(max_speedup, float(block_shift.max(initial=0.0)))
    if gained:
        raise ValueError(f"Closure made {gained} global cells newly reachable")
    if max_speedup > CLOSURE_TOLERANCE_SECONDS:
        raise ValueError(f"Closure produced faster global paths: {max_speedup:.9g} seconds")
    return dict(
        paired_reachable_cells=shared,
        newly_unreachable_cells=lost,
        newly_reachable_cells=gained,
        max_speedup_seconds=max_speedup,
    )


def summarize(
    control: ce8.Control,
    predictions: dict[Variant, FloatArray],
    mode: Mode,
) -> tuple[list[ce8.Row], list[ce8.Row], list[ce8.Row]]:
    """Aggregate publication residuals and signed perturbations on explicit supports."""
    intervention = "noaa" if mode == "baseline" else "cut"
    variants = [(grid, scenario) for grid in (GEBCO, ETOPO) for scenario in ("app", intervention)]
    if predictions.keys() != set(variants):
        raise ValueError("Expected the four declared variants")
    hours, samples = control.hour, control.samples
    weights = samples.length_m
    finite = {variant: np.isfinite(values) for variant, values in predictions.items()}
    common = np.logical_and.reduce(list(finite.values()))
    windows = [
        ("global_1_30h", np.ones(len(hours), dtype=bool)),
        (
            "northern_australia_30h",
            (hours == ce13.HOUR) & ce13.within(samples.lon, samples.lat, ce13.TARGET),
        ),
        (
            "early_pacific",
            (hours >= PACIFIC_HOURS.start)
            & (hours < PACIFIC_HOURS.stop)
            & ce13.within(samples.lon % 360, samples.lat, PACIFIC_BOUNDS),
        ),
    ]
    hourly: list[ce8.Row] = []
    slices: list[ce8.Row] = []
    paired: list[ce8.Row] = []
    comparisons = [
        ((GEBCO, intervention), (GEBCO, "app"), "same_grid"),
        ((ETOPO, intervention), (ETOPO, "app"), "same_grid"),
        ((ETOPO, "app"), (GEBCO, "app"), "grid"),
        ((ETOPO, intervention), (GEBCO, intervention), "grid"),
    ]
    categories: list[tuple[str, int | None, Bools]] = [
        ("global_hour", hour, hours == hour) for hour in ce8.HOURS
    ]
    categories.extend((label, None, mask) for label, mask in windows)
    reference_minutes = 60 * hours
    for label, hour, select in categories:
        for grid, scenario in variants:
            key = grid, scenario
            residual = predictions[key][select] - reference_minutes[select]
            for support, eligible in (("individual", finite[key]), ("common", common)):
                stats = ce8.residual_stats(residual, weights[select], eligible[select])
                row: ce8.Row = dict(
                    event_id=control.event_id,
                    slice=label,
                    hour=hour,
                    grid=grid,
                    scenario=scenario,
                    support=support,
                    **stats,
                )
                (hourly if hour is not None else slices).append(row)
        for variant, reference, contrast in comparisons:
            pair = select & finite[variant] & finite[reference]
            matched = select & common
            lost = select & finite[reference] & ~finite[variant]
            gained = select & ~finite[reference] & finite[variant]
            numerator, baseline = predictions[variant], predictions[reference]
            pair_delta = ce8.residual_stats(
                numerator[pair] - baseline[pair], weights[pair], pair[pair]
            )
            all_delta = ce8.residual_stats(
                numerator[matched] - baseline[matched],
                weights[matched],
                matched[matched],
            )
            paired.append(
                dict(
                    event_id=control.event_id,
                    slice=label,
                    hour=hour,
                    contrast=contrast,
                    grid=variant[0],
                    scenario=variant[1],
                    reference_grid=reference[0],
                    reference_scenario=reference[1],
                    paired_sample_count=pair_delta["sample_count_valid"],
                    paired_length_km=pair_delta["length_km_valid"],
                    paired_signed_shift_min=pair_delta["signed_mean_min"],
                    paired_absolute_shift_min=pair_delta["mae_min"],
                    common_sample_count=all_delta["sample_count_valid"],
                    common_length_km=all_delta["length_km_valid"],
                    common_signed_shift_min=all_delta["signed_mean_min"],
                    common_absolute_shift_min=all_delta["mae_min"],
                    sample_count_newly_unreachable=int(lost.sum()),
                    length_km_newly_unreachable=float(weights[lost].sum() / 1000),
                    sample_count_newly_reachable=int(gained.sum()),
                    length_km_newly_reachable=float(weights[gained].sum() / 1000),
                )
            )
    return hourly, slices, paired


def check_ce12(control: ce8.Control, app_minutes: FloatArray, old: list[dict[str, str]]) -> None:
    """Reconcile every hour of the GEBCO app-source run with committed CE12."""
    rows = [
        r
        for r in old
        if (r["event_id"], r["resolution_arcmin"], r["method"], r["support"])
        == (control.event_id, "6", "fmm", "individual")
    ]
    by_hour = {int(r["hour"]): r for r in rows}
    if len(rows) != len(ce8.HOURS) or by_hour.keys() != set(ce8.HOURS):
        raise ValueError(f"Missing or duplicate CE12 parity rows for {control.event_id}")
    for hour, row in by_hour.items():
        choice = control.hour == hour
        values = app_minutes[choice]
        new = ce8.residual_stats(
            values - 60 * hour, control.samples.length_m[choice], np.isfinite(values)
        )
        for field, value in new.items():
            prior = row[field]
            if field.startswith("sample_count"):
                equal = value == int(prior)
            else:
                equal = (value is None and prior == "NA") or (
                    isinstance(value, (int, float))
                    and prior != "NA"
                    and isclose(float(value), float(prior), abs_tol=PARITY_TOLERANCE, rel_tol=0)
                )
            if not equal:
                raise ValueError(f"CE12 parity failed: {control.event_id}, hour {hour}, {field}")


@dataclass(frozen=True)
class Source:
    """Declared source position and unrelocated containing cell."""

    lon: float
    lat: float
    row: int
    col: int
    depth_m: float

    @property
    def wet(self) -> bool:
        return bool(np.isfinite(self.depth_m) and self.depth_m > 0)


def source_at(grid: BathymetryGrid, lon: float, lat: float) -> Source:
    """Resolve the CE8 pixel convention, preserving dry sources for accounting."""
    if not (np.isfinite(lon) and -90 <= lat <= 90):
        raise ValueError("Invalid source coordinate")
    y, x = ce8.containing_pixels(grid, np.array([lon]), np.array([lat]))
    row, col = int(y[0]), int(x[0])
    return Source(lon, lat, row, col, -float(grid.elevation_m[row, col]))


def source_record(
    control: ce8.Control,
    grid_name: str,
    grid: BathymetryGrid,
    scenario: str,
    source: Source,
    reuse: bool,
) -> ce8.Row:
    """Record actual decimal positions, containing pixels and source offsets."""
    cell_lon, cell_lat = float(grid.lon[source.col]), float(grid.lat[source.row])
    return dict(
        event_id=control.event_id,
        grid=grid_name,
        scenario=scenario,
        source_lon=source.lon,
        source_lat=source.lat,
        row=source.row,
        col=source.col,
        cell_lon=cell_lon,
        cell_lat=cell_lat,
        source_wet=source.wet,
        depth_m=source.depth_m if np.isfinite(source.depth_m) else None,
        offset_km=float(haversine_m(source.lon, source.lat, cell_lon, cell_lat).item() / 1000),
        same_pixel_as_app=reuse,
        reused_app_field=scenario == "noaa" and reuse,
        **control.metadata,
    )


def sample_source(
    grid: BathymetryGrid,
    source: Source,
    y: ce8.Ints,
    x: ce8.Ints,
) -> FloatArray:
    """Retain only the target values; a dry source is unseeded, never relocated."""
    if not source.wet:
        return np.full(len(y), np.inf)
    return solve(grid, source.row, source.col, "fmm")[y, x] / 60


def compare_grid(
    grid: BathymetryGrid,
    grid_name: str,
    controls: list[ce8.Control],
    mode: Mode,
    noaa: dict[str, tuple[float, float]],
    ce12: list[dict[str, str]],
) -> tuple[dict[str, dict[Variant, FloatArray]], list[ce8.Row], list[ce8.Row], list[ce8.Row]]:
    """Run one relief source; keep two fields only during the chunked closure check."""
    results: dict[str, dict[Variant, FloatArray]] = {}
    sources: list[ce8.Row] = []
    checks: list[ce8.Row] = []
    topology: list[ce8.Row] = []
    for control in controls:
        event_id = control.event_id
        y, x = ce8.containing_pixels(grid, control.samples.lon, control.samples.lat)
        app = source_at(grid, control.source_lon, control.source_lat)
        sources.append(source_record(control, grid_name, grid, "app", app, True))
        if mode == "baseline":
            archived = source_at(grid, *noaa[event_id])
            reuse = (app.row, app.col) == (archived.row, archived.col)
            initial = sample_source(grid, app, y, x)
            if grid_name == GEBCO:
                check_ce12(control, initial, ce12)
            alternative = initial if reuse else sample_source(grid, archived, y, x)
            sources.append(source_record(control, grid_name, grid, "noaa", archived, reuse))
            scenario = "noaa"
        else:
            from analysis.story.historical_relief import close_torres, corridor_audit

            if not app.wet:
                raise ValueError(
                    f"Closure needs an unchanged wet app source: {grid_name}/{event_id}"
                )
            native = solve(grid, app.row, app.col, "fmm")
            initial = native[y, x] / 60
            if grid_name == GEBCO:
                check_ce12(control, initial, ce12)
            adjusted = close_torres(grid)
            if not topology:
                resolution = 6 if grid_name == GEBCO else 2
                topology = [
                    dict(grid=grid_name, **row)
                    for row in corridor_audit(grid, adjusted, resolution)
                ]
                for row in topology:
                    wet_endpoints = all(
                        row[key] is True
                        for key in (
                            "native_west_wet",
                            "native_east_wet",
                            "closed_west_wet",
                            "closed_east_wet",
                        )
                    )
                    if not (
                        wet_endpoints
                        and row["native_four_connected"] is True
                        and row["closed_four_connected"] is False
                    ):
                        raise ValueError(
                            f"{grid_name}/{row['extent']}: corridor topology gate failed"
                        )
                if {row["extent"] for row in topology} != {"narrow", "wide"}:
                    raise ValueError(f"{grid_name}: missing two-box corridor topology evidence")
            cut_source = source_at(adjusted, app.lon, app.lat)
            if cut_source != app:
                raise ValueError(f"Closure altered app source pixel: {grid_name}/{event_id}")
            cut = solve(adjusted, app.row, app.col, "fmm")
            try:
                checks.append(dict(event_id=event_id, grid=grid_name, **check_closure(native, cut)))
            except ValueError as exc:
                raise ValueError(f"{grid_name}/{event_id}: {exc}") from exc
            alternative = cut[y, x] / 60
            del native, cut, adjusted
            scenario = "cut"
            sources.append(source_record(control, grid_name, grid, scenario, cut_source, True))
        results[event_id] = {(grid_name, "app"): initial, (grid_name, scenario): alternative}
    return results, sources, checks, topology


def run(source_root: Path, grid_root: Path, output_dir: Path, mode: Mode) -> None:
    """Run the fixed two-event split and publish only after all applicable gates pass."""
    from analysis.story.historical_relief import ETOPO_SHA256, load_etopo

    if output_dir.exists() and (not output_dir.is_dir() or any(output_dir.iterdir())):
        raise ValueError(f"Output must be a new or empty directory: {output_dir}")
    reference = (grid_root / CE12_REFERENCE).read_bytes()
    if sha256(reference).hexdigest() != CE12_SHA:
        raise ValueError("Committed CE12 parity reference SHA-256 mismatch")
    ce12 = list(csv.DictReader(StringIO(reference.decode("utf-8"))))
    controls = [
        c
        for c in ce8.load_controls(source_root, grid_root / ce8.EVENTS, "evaluation")
        if c.event_id in ce13.EVENTS
    ]
    noaa: dict[str, tuple[float, float]] = {}
    catalog_hashes: dict[str, str] = {}
    if mode == "baseline":
        from scripts.story.audit_noaa_sources import SOURCES, ncei_coordinates

        noaa = {c.event_id: ncei_coordinates(source_root, c.event_id) for c in controls}
        catalog_hashes = {c.event_id: SOURCES[c.event_id].event_sha256 for c in controls}
    gebco, sources, checks, topology = compare_grid(
        load_bathymetry(grid_root, 6),
        GEBCO,
        controls,
        mode,
        noaa,
        ce12,
    )
    etopo, etopo_sources, etopo_checks, etopo_topology = compare_grid(
        load_etopo(grid_root),
        ETOPO,
        controls,
        mode,
        noaa,
        ce12,
    )
    sources.extend(etopo_sources)
    checks.extend(etopo_checks)
    topology.extend(etopo_topology)
    hourly: list[ce8.Row] = []
    slices: list[ce8.Row] = []
    paired: list[ce8.Row] = []
    for control in controls:
        event = control.event_id
        h, s, p = summarize(control, gebco[event] | etopo[event], mode)
        hourly.extend(h)
        slices.extend(s)
        paired.extend(p)
    output_dir.mkdir(parents=True, exist_ok=True)
    outputs = {
        "event-hour.csv": hourly,
        "slices.csv": slices,
        "paired.csv": paired,
        "sources.csv": sources,
    }
    for name, rows in outputs.items():
        ce8.write_table(output_dir / name, rows)
    manifest = dict(
        mode=mode,
        events=list(ce13.EVENTS),
        hours=list(ce8.HOURS),
        comparison="exploratory model concordance, not NOAA settings or operational validation",
        support="common requires all four variants finite; pair requires both finite",
        regional_hour=ce13.HOUR,
        regional_bounds=ce13.TARGET,
        early_pacific_hours=list(PACIFIC_HOURS),
        early_pacific_bounds_lon360=PACIFIC_BOUNDS,
        geo_bounds="west and south inclusive; east and north exclusive",
        sample_length_limit_m=ce8.MAX_SEGMENT_M,
        ce12_hourly_parity=dict(sha256=CE12_SHA, passed=True, absolute_tolerance=PARITY_TOLERANCE),
        gebco_sha256=REFINEMENT_HASH,
        etopo_sha256=ETOPO_SHA256,
        noaa_source_catalog_sha256=catalog_hashes,
        global_closure_tolerance_seconds=CLOSURE_TOLERANCE_SECONDS,
        global_closure=checks,
        corridor_topology=topology,
        outputs={
            name: dict(rows=len(rows), sha256=sha256((output_dir / name).read_bytes()).hexdigest())
            for name, rows in outputs.items()
        },
    )
    with (output_dir / "manifest.json").open("x", encoding="utf-8") as file:
        json.dump(manifest, file, indent=2)
        file.write("\n")


def main() -> None:
    """Choose either source-location or closure sensitivity for the fixed pair."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--mode", choices=("baseline", "closure"), required=True)
    args = parser.parse_args()
    run(args.source_root, ROOT, args.output_dir, args.mode)
    print(f"Wrote {args.mode} concordance after CE12 parity → {args.output_dir}")


if __name__ == "__main__":
    main()
