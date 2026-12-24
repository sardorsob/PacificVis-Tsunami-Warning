"""Offline southwest-aligned 4′ ETOPO sensitivity for the three D-037 holds."""

import argparse
import json
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from analysis.story.bathymetry import BathymetryGrid, FloatArray, haversine_m, source_cell
from analysis.story.fast_marching import solve
from analysis.story.grid_gaps import summarize, tally
from analysis.story.grid_scale import BLOCK, DRY, MISSING, MIXED, STATE_NAMES, WET
from analysis.story.historical_relief import ETOPO_PATH, ETOPO_SHA256, load_etopo
from scripts.story.benchmark_bathymetry import Row, containing_pixels
from scripts.story.grid_scenarios import INPUTS, SCALE_HOLDS, candidates
from scripts.story.retain_travel import ROOT, STORY, check_field, digest
from scripts.story.torres_depth_test import source_component
from scripts.story.travel_probes import probe_axes

COASTAL_BLOCK = 2
FIELD_ROOT = ROOT / "data/interim/coastal-scale-v1"
REPORT_ROOT = STORY / "coastal-scale-v1"
LABELS = {
    "official20100227063411530_30": "Maule 2010",
    "usp0009j4n": "Lakatoro 1999",
    "usp000bbpf": "Aitape 2002",
}
type Cell = tuple[int, int]
type States = NDArray[np.uint8]


def _step(axis: FloatArray) -> float:
    """Reject axes that are not regular, ascend, or cannot be partitioned in pairs."""
    if axis.ndim != 1 or axis.size < 2 or axis.size % 2:
        raise ValueError("Expected an even, nonempty pixel-center axis")
    step = float((axis[-1] - axis[0]) / (axis.size - 1))
    if not (step > 0 and np.allclose(np.diff(axis), step, atol=1e-10, rtol=0)):
        raise ValueError("Expected regular ascending pixel centers")
    return step


def coarsen_four(grid: BathymetryGrid) -> tuple[BathymetryGrid, States]:
    """Group 2×2 native cells, using true midpoints and spherical wet-cell areas."""
    _step(grid.lon)
    dlat = _step(grid.lat)
    if grid.elevation_m.shape != (grid.lat.size, grid.lon.size):
        raise ValueError("Elevation shape does not match coordinate axes")
    edges = grid.lat[0] + (np.arange(grid.lat.size + 1) - 0.5) * dlat
    if edges[0] < -90 - 1e-10 or edges[-1] > 90 + 1e-10:
        raise ValueError("Latitude pixel edges must not cross a pole")

    rows, cols = grid.lat.size // COASTAL_BLOCK, grid.lon.size // COASTAL_BLOCK
    weights = np.diff(np.sin(np.deg2rad(edges))).reshape(rows, COASTAL_BLOCK)
    weights /= COASTAL_BLOCK * weights.sum(axis=1, keepdims=True)
    elevation = np.empty((rows, cols), dtype=np.float64)
    states = np.empty((rows, cols), dtype=np.uint8)
    for first in range(0, rows, 64):
        end = min(first + 64, rows)
        cells = grid.elevation_m[first * 2 : end * 2].reshape(end - first, 2, cols, 2)
        finite, wet = np.isfinite(cells), cells < 0
        codes = np.where(wet.all(axis=(1, 3)), WET, np.where(wet.any(axis=(1, 3)), MIXED, DRY))
        states[first:end] = np.where(finite.all(axis=(1, 3)), codes, MISSING)
        anchor = np.where(finite[:, 0, :, 0], cells[:, 0, :, 0], 0)
        delta = np.where(finite, cells, 0) - anchor[:, None, :, None]
        mean = anchor + np.einsum("rycx,ry->rc", delta, weights[first:end])
        elevation[first:end] = np.where(states[first:end] == WET, mean, np.nan)
    lon = grid.lon.reshape(-1, COASTAL_BLOCK).mean(axis=1)
    lat = grid.lat.reshape(-1, COASTAL_BLOCK).mean(axis=1)
    return BathymetryGrid(lon, lat, elevation), states


def describe_block(grid: BathymetryGrid, native_source: Cell, width: int) -> dict[str, object]:
    """Record the aligned block, its constituent elevations and why it may be held."""
    br, bc = (index // width for index in native_source)
    r, c = br * width, bc * width
    block = grid.elevation_m[r : r + width, c : c + width]
    finite = np.isfinite(block)
    wet = int(np.count_nonzero(finite & (block < 0)))
    state = MISSING if not finite.all() else WET if wet == block.size else MIXED if wet else DRY
    return {
        "row": br,
        "col": bc,
        "wet_native_cells": wet,
        "native_cell_count": int(block.size),
        "state": STATE_NAMES[state],
        "native_elevations_m_south_first": [
            [float(z) if np.isfinite(z) else None for z in row] for row in block
        ],
    }


def measure(
    grid: BathymetryGrid,
    cell: Cell,
    path: Path,
    probe_lon: FloatArray,
    probe_lat: FloatArray,
    area: FloatArray,
    states: States | None = None,
) -> tuple[FloatArray, dict[str, object]]:
    """Check graph reachability independently, save the field, and sample every stratum."""
    wet = np.isfinite(grid.elevation_m) & (grid.elevation_m < 0)
    field = solve(grid, *cell, "fmm", periodic=True)
    check_field(field, wet, *cell)
    component = source_component(grid.elevation_m, cell)
    if not np.array_equal(np.isfinite(field), component):
        raise ValueError(f"FMM reachability differs from independent periodic connectivity: {path}")

    y, x = containing_pixels(grid, probe_lon, probe_lat)
    sampled_wet = wet[y, x]
    z = grid.elevation_m[y, x]
    codes = np.where(np.isfinite(z), np.where(sampled_wet, WET, DRY), MISSING)
    if states is not None:
        codes = states[y, x]
    samples = field[y, x]
    counts: Row = {}
    for key, code in zip(STATE_NAMES, (WET, DRY, MIXED, MISSING), strict=True):
        tally(counts, key, codes == code, area)
    tally(counts, "reachable", np.isfinite(samples), area)
    tally(counts, "wet_disconnected", sampled_wet & ~np.isfinite(samples), area)
    with path.open("xb") as handle:
        np.save(handle, field, allow_pickle=False)
    return samples, {
        "file": path.name,
        "sha256": digest(path),
        "shape_lat_lon": list(field.shape),
        "wet_cells": int(wet.sum()),
        "reachable_cells": int(component.sum()),
        "source_time_s": float(field[cell]),
        "probes": counts,
    }


def _write_report(path: Path, rows: list[str]) -> None:
    """Write the public-methods summary without exposing raw local model fields."""
    text = [
        "# Coastal grid experiment: ETOPO2v2c at 4′",
        "",
        "The fixed 4′ mask admits two of the three starts held by the 6′ mask. "
        "Lakatoro remains held. This is a separate research sensitivity test: "
        "no display comparison, rerouting, or change to the atlas's "
        "standard 6′ resolution results.",
        "",
        "| Event | 6′ source block | 4′ source block | Common finite probes | "
        "Mean 4′ − 2′ (min) | Mean absolute gap (min) |",
        "| --- | --- | --- | ---: | ---: | ---: |",
        *rows,
        "",
        "Read the [run data](results.json) for the exact sources and blocks, reachability, "
        "paired and unpaired probe counts and areas, and local field checksums. "
        "The minus sign means the 4′ run arrives earlier in the area-weighted mean.",
        "",
        "## Methods and limits",
        "",
        "We use the NOAA NGDC 2006 ETOPO2v2c 2′ cell-registered relief "
        "([source, version, and pinned ZIP](../noaa-routing-v1/protocol.md)). "
        "The archived ZIP was retrieved on 16 December 2026. Elevations are signed meters, "
        "−32768 is NoData, and axes are geographic longitude and latitude in degrees. "
        "No new datum or survey precision is inferred.",
        "",
        "We group 2×2 native cells from the global southwest corner. The coarse coordinates "
        "are the actual centers of those blocks. All four elevations must be finite and negative; "
        "then we weight depths by spherical cell area. "
        "Missing takes precedence over dry and mixed; "
        "blocked cells never receive a depth. The 6′ column describes the corresponding 3×3 "
        "source block, not a new 6′ run.",
        "",
        "The origin and epicentre stay fixed. Each resolution seeds zero elapsed seconds in "
        "the containing cell, whose center can differ by resolution. The fast-marching calculation "
        "uses long-wave speed √(9.81 × depth in meters) on a sphere of radius 6,371 km. "
        "Its finite cells must match the independently labeled four-connected source component "
        "with longitude wrap only. Held cases have no 4′ field and no paired statistics.",
        "",
        "Both grids sample the same 64,800 one-degree strata, each +0.55° from the "
        "southwest corner. We sample containing cells without interpolation and weight by "
        "spherical stratum area. The reported differences use all probes finite in both runs, "
        "without screen filters for coast, elapsed time, or agreement. The 30-hour counts in "
        "the run data describe coverage only; they do not filter the differences. The means "
        "do not describe every region, and the 4′ mask may close water paths present at 2′.",
        "",
        "The experiment does not locate a rupture, establish which resolution is more accurate, "
        "or predict observed arrival, wave height, or warning lead time.",
        "",
        "## Reproduce",
        "",
        "From the repository root, set `GRID_ROOT` to the directory containing the pinned "
        "ZIP under `data/raw/etopo`. Use unused run names:",
        "",
        "```sh",
        '.venv/bin/python -m scripts.story.coastal_scale --grid-root "$GRID_ROOT" \\',
        "  --out data/interim/coastal-scale-v1/recheck \\",
        "  --report artifacts/eda/story/coastal-scale-v1/recheck",
        "cmp artifacts/eda/story/coastal-scale-v1/{results.json,recheck/results.json}",
        "```",
    ]
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(text) + "\n")


def run(grid_root: Path, out: Path, report: Path) -> None:
    """Write only to new, isolated coastal-research directories."""
    if (
        out.exists()
        or out.is_symlink()
        or out.resolve() != out.absolute()
        or not out.resolve().is_relative_to(FIELD_ROOT)
        or report.exists()
        or report.is_symlink()
        or report.resolve() != report.absolute()
        or not report.resolve().is_relative_to(REPORT_ROOT)
    ):
        raise ValueError("Use fresh destinations in the coastal-scale-v1 output roots")
    if LABELS.keys() != SCALE_HOLDS:
        raise ValueError("Unexpected coastal hold cohort")
    cases = candidates()
    native = load_etopo(grid_root)
    coarse, states = coarsen_four(native)
    lon, lat, area = probe_axes()
    probe_lon, probe_lat = np.tile(lon, len(lat)), np.repeat(lat, len(lon))
    out.mkdir(parents=True)
    results: dict[str, dict[str, object]] = {}
    rows: list[str] = []
    for eid, label in LABELS.items():
        case = cases[eid]
        event = case.event
        x, y = event["longitude"], event["latitude"]
        base = case.locate(native, "etopo")
        block6 = describe_block(native, base, BLOCK)
        block4 = describe_block(native, base, COASTAL_BLOCK)
        cell4 = base[0] // COASTAL_BLOCK, base[1] // COASTAL_BLOCK
        actual_y, actual_x = containing_pixels(coarse, np.array([x]), np.array([y]))
        state = STATE_NAMES[int(states[cell4])]
        if (
            block6["state"] != "mixed"
            or block4["state"] != state
            or (int(actual_y[0]), int(actual_x[0])) != cell4
        ):
            raise ValueError(f"Unexpected source-block registration or state: {eid}")
        block4.update(
            latitude=float(coarse.lat[cell4[0]]),
            longitude=float(coarse.lon[cell4[1]]),
            elevation_m=float(coarse.elevation_m[cell4]) if state == "wet" else None,
            offset_from_epicentre_m=float(
                haversine_m(x, y, coarse.lon[cell4[1]], coarse.lat[cell4[0]])
            ),
        )
        result: dict[str, object] = {
            "label": label,
            "epicentre": {"lon": x, "lat": y, "origin_utc": event["origin_time_utc"]},
            "native_source": {
                "row": base[0],
                "col": base[1],
                "latitude": float(native.lat[base[0]]),
                "longitude": float(native.lon[base[1]]),
                "elevation_m": float(native.elevation_m[base]),
                "offset_from_epicentre_m": float(
                    haversine_m(x, y, native.lon[base[1]], native.lat[base[0]])
                ),
            },
            "source_block_6min": block6,
            "source_block_4min": block4,
            "status": "held",
            "reason": f"source_block_{state}" if state != "wet" else None,
            "fields": None,
            "pair": None,
        }
        common = signed = absolute = "—"
        if state == "wet":
            if source_cell(coarse, x, y) != cell4:
                raise ValueError(f"Source must stay in its containing cell: {eid}")
            a, a_field = measure(native, base, out / f"{eid}-2min.npy", probe_lon, probe_lat, area)
            b, b_field = measure(
                coarse, cell4, out / f"{eid}-4min.npy", probe_lon, probe_lat, area, states
            )
            if np.any(np.isfinite(b) & ~np.isfinite(a)):
                raise ValueError(f"4′ path has no matching connected native probe: {eid}")
            pair = summarize(a, b, area)
            result.update(status="compared", fields={"2min": a_field, "4min": b_field}, pair=pair)
            common = str(pair["both_finite_count"])
            signed_mean, absolute_mean = pair["signed_mean_min"], pair["absolute_mean_min"]
            if isinstance(signed_mean, float) and isinstance(absolute_mean, float):
                signed, absolute = f"{signed_mean:.3f}", f"{absolute_mean:.3f}"
        rows.append(
            f"| {label} | {block6['wet_native_cells']}/9 wet ({block6['state']}) | "
            f"{block4['wet_native_cells']}/4 wet ({state}) | {common} | {signed} | {absolute} |"
        )
        results[eid] = result

    report.mkdir(parents=True)
    with (report / "results.json").open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(
            {
                "schema_version": 1,
                "scope": "historical_sensitivity_only",
                "time_zero": "catalog_origin_hypothetical_point_source",
                "probe_support": "global_1deg_strata_offset_0.55deg_containing_cell_no_screen",
                "field_units": "elapsed_seconds",
                "inputs_sha256": {
                    ETOPO_PATH.as_posix(): ETOPO_SHA256,
                    **{path.relative_to(ROOT).as_posix(): pin for path, pin in INPUTS.items()},
                },
                "coastal_grid": {
                    "registration": "southwest_aligned_cell_centers",
                    "spacing_arcmin": 4,
                    "shape_lat_lon": list(states.shape),
                    "state_counts": {
                        name: int(np.count_nonzero(states == code))
                        for code, name in enumerate(STATE_NAMES)
                    },
                },
                "events": results,
            },
            handle,
            allow_nan=False,
            indent=2,
            sort_keys=True,
        )
        handle.write("\n")
    _write_report(report / "report.md", rows)


def main() -> None:
    """Run the fixed coastal experiment from explicitly mounted local inputs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grid-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=FIELD_ROOT)
    parser.add_argument("--report", type=Path, default=REPORT_ROOT)
    args = parser.parse_args()
    run(args.grid_root, args.out, args.report)


if __name__ == "__main__":
    main()
