"""Compare two local 1′ FMM nests for two fixed 30-hour NOAA contours."""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from analysis.story.bathymetry import (  # noqa: E402
    REFINEMENT_HASH,
    BathymetryGrid,
    FloatArray,
    load_bathymetry,
    source_cell,
)
from analysis.story.fast_marching import solve, solve_boundary  # noqa: E402
from scripts.story import benchmark_bathymetry as ce8  # noqa: E402
from scripts.story.audit_torres_strait import (  # noqa: E402
    TILE_BOUNDS,
    TILE_SHA,
    Bounds,
    crop,
    load_tile,
    orientation_check,
)

EVENTS = ("usp000h1ys", "usc000f1s0")
PARENT_RESOLUTION = 6
FINE_RESOLUTION = 1
BOXES = {"wide": TILE_BOUNDS, "inset": (124, 148, -24, -4)}
TARGET = (130, 150, -20, -10)
HOUR = 30
REPLAY_TOL_SECONDS = 1e-5
PARENT = "parent_6min"
RELIEF = ("native", "replicated_6min")
VARIANTS = (PARENT, *(f"{label}_{relief}" for label in BOXES for relief in RELIEF))
type Bools = NDArray[np.bool_]


def within(lon: FloatArray, lat: FloatArray, bounds: Bounds) -> Bools:
    """A half-open box on the original geographic coordinates."""
    west, east, south, north = bounds
    return (lon >= west) & (lon < east) & (lat >= south) & (lat < north)


def pixels(axis: FloatArray, coordinates: FloatArray, minutes: int) -> ce8.Ints:
    """Find containing cells on a registered arcminute axis, without interpolation."""
    lower = round(float(axis[0]) * 60 - minutes / 2)
    idx = np.floor((coordinates * 60 - lower) / minutes).astype(np.int64)
    if np.any((idx < 0) | (idx >= len(axis))):
        raise ValueError("Coordinate is outside the requested registered crop")
    return idx


def wet(elevation: FloatArray) -> Bools:
    """Wet cells have finite, strictly negative signed relief."""
    return np.isfinite(elevation) & (elevation < 0)


def boundary_values(
    parent: BathymetryGrid,
    parent_seconds: FloatArray,
    child: BathymetryGrid,
    child_minutes: int,
) -> FloatArray:
    """Seed wet perimeter cells from their finite wet 6′ containing parent cell."""
    if parent_seconds.shape != parent.elevation_m.shape or child_minutes not in (1, 6):
        raise ValueError("Unexpected parent field shape or child registration")
    y = pixels(parent.lat, child.lat, PARENT_RESOLUTION)
    x = pixels(parent.lon, child.lon, PARENT_RESOLUTION)
    rim = np.zeros(child.elevation_m.shape, dtype=bool)
    rim[[0, -1], :] = True
    rim[:, [0, -1]] = True
    iy, ix = np.where(rim)
    coarse_z = parent.elevation_m[y[iy], x[ix]]
    arrival = parent_seconds[y[iy], x[ix]]
    valid = wet(coarse_z) & wet(child.elevation_m[iy, ix]) & np.isfinite(arrival)
    boundary: FloatArray = np.full(child.elevation_m.shape, np.inf)
    boundary[iy[valid], ix[valid]] = arrival[valid]
    return boundary


def seed_counts(boundary: FloatArray) -> dict[str, int]:
    """Count finite seeds on each face, and corner cells once in the total."""
    finite = np.isfinite(boundary)
    return dict(
        seed_south=int(np.count_nonzero(finite[0, :])),
        seed_north=int(np.count_nonzero(finite[-1, :])),
        seed_west=int(np.count_nonzero(finite[:, 0])),
        seed_east=int(np.count_nonzero(finite[:, -1])),
        seed_total=int(np.count_nonzero(finite)),
    )


def check_replay(parent_crop: FloatArray, nested_crop: FloatArray) -> float:
    """Fail closed unless a 6′ crop reproduces both parent support and times."""
    finite = np.isfinite(parent_crop)
    if not np.array_equal(finite, np.isfinite(nested_crop)):
        raise ValueError("6→6 replay reachability differs from the parent crop")
    max_error = float(np.max(np.abs(nested_crop[finite] - parent_crop[finite]), initial=0.0))
    if not np.any(finite) or max_error > REPLAY_TOL_SECONDS:
        raise ValueError(f"6→6 replay exceeds tolerance or is unseeded: {max_error:.9g} seconds")
    return max_error


@dataclass(frozen=True)
class Variant:
    """One set of line-sampled times in minutes and its seed diagnostics."""

    minutes: FloatArray
    metadata: ce8.Row


def summarize(
    event_id: str,
    samples: ce8.LineSamples,
    variants: dict[str, Variant],
) -> list[ce8.Row]:
    """Use exactly one finite, in-inset support for every nested comparison."""
    if variants.keys() != set(VARIANTS):
        raise ValueError("Expected parent plus both relief choices in each crop")
    target = within(samples.lon, samples.lat, TARGET)
    inset = target & within(samples.lon, samples.lat, BOXES["inset"])
    weights = samples.length_m
    finite = {key: np.isfinite(variant.minutes) for key, variant in variants.items()}
    common = inset & np.logical_and.reduce(list(finite.values()))

    def count_and_length(mask: Bools, label: str) -> ce8.Row:
        return {
            f"{label}_sample_count": int(mask.sum()),
            f"{label}_length_km": float(weights[mask].sum() / 1000),
        }

    def metrics(values: FloatArray, mask: Bools) -> tuple[float | None, float | None]:
        if not np.any(mask):
            return None, None
        return (
            float(np.average(values[mask], weights=weights[mask])),
            float(np.average(np.abs(values[mask]), weights=weights[mask])),
        )

    limits: ce8.Row = dict(
        event_id=event_id,
        hour=HOUR,
        **count_and_length(target, "region"),
        **count_and_length(inset, "inset_region"),
        **count_and_length(target & ~inset, "removed_outside_inset"),
        **count_and_length(common, "common"),
    )
    cases = [("solution", name, PARENT if name != PARENT else None) for name in VARIANTS]
    cases += [("boundary_pair", f"inset_{relief}", f"wide_{relief}") for relief in RELIEF]
    rows: list[ce8.Row] = []
    for kind, name, reference in cases:
        variant = variants[name]
        own = target & finite[name]
        hours_error = variant.minutes - 60 * HOUR
        own_signed, own_mae = metrics(hours_error, own)
        matched_signed, matched_mae = metrics(hours_error, common)
        difference = np.full(len(weights), np.nan)
        if reference:
            np.subtract(variant.minutes, variants[reference].minutes, out=difference, where=common)
        shift, shift_mae = metrics(difference, common) if reference else (None, None)
        row: ce8.Row = dict(
            **limits,
            row_kind=kind,
            variant=name,
            paired_reference=reference,
            **count_and_length(own, "own_valid"),
            **count_and_length(own & inset, "own_valid_inset"),
            own_signed_mean_min=own_signed,
            own_mae_min=own_mae,
            common_signed_mean_min=matched_signed,
            common_mae_min=matched_mae,
            paired_signed_shift_min=shift,
            paired_absolute_shift_min=shift_mae,
            replay_max_seconds=None,
            replay_finite_cells=None,
            seed_south=None,
            seed_north=None,
            seed_west=None,
            seed_east=None,
            seed_total=None,
        )
        row.update(variant.metadata)
        rows.append(row)
    return rows


def sample_field(
    grid: BathymetryGrid,
    field: FloatArray,
    samples: ce8.LineSamples,
    bounds: Bounds,
    minutes: int,
) -> FloatArray:
    """Look up containing-cell times; targets outside the actual solve are absent."""
    inside = within(samples.lon, samples.lat, bounds)
    y = pixels(grid.lat, samples.lat[inside], minutes)
    x = pixels(grid.lon, samples.lon[inside], minutes)
    values: FloatArray = np.full(len(samples.lon), np.inf)
    values[inside] = field[y, x] / 60
    return values


def run(source_root: Path, grid_root: Path, output: Path) -> None:
    """Replay both parent crops first, then run the paired 1′ comparison."""
    if output.exists():
        raise ValueError("--output must be a new CSV path")
    controls = [
        c
        for c in ce8.load_controls(source_root, grid_root / ce8.EVENTS, "evaluation")
        if c.event_id in EVENTS
    ]
    parent = load_bathymetry(grid_root, PARENT_RESOLUTION)
    coarse = {name: crop(parent, bounds) for name, bounds in BOXES.items()}
    parent_fields: dict[str, FloatArray] = {}
    replays: dict[tuple[str, str], ce8.Row] = {}
    for control in controls:
        if any(
            within(np.array([control.source_lon]), np.array([control.source_lat]), bounds)[0]
            for bounds in BOXES.values()
        ):
            raise ValueError(f"Epicenter lies inside a nested crop: {control.event_id}")
        row, col = source_cell(parent, control.source_lon, control.source_lat)
        field = solve(parent, row, col, "fmm")
        parent_fields[control.event_id] = field
        for label, child in coarse.items():
            boundary = boundary_values(parent, field, child, PARENT_RESOLUTION)
            y = pixels(parent.lat, child.lat, PARENT_RESOLUTION)
            x = pixels(parent.lon, child.lon, PARENT_RESOLUTION)
            expected = field[np.ix_(y, x)]
            try:
                replay = solve_boundary(child, boundary)
                max_error = check_replay(expected, replay)
            except ValueError as exc:
                raise ValueError(f"{control.event_id} {label}: {exc}") from exc
            replays[control.event_id, label] = dict(
                replay_max_seconds=max_error,
                replay_finite_cells=int(np.isfinite(expected).sum()),
            )

    tile = load_tile(grid_root)
    orientation = orientation_check(tile, parent)
    rows: list[ce8.Row] = []
    for control in controls:
        field = parent_fields.pop(control.event_id)
        is_hour = control.hour == HOUR
        samples = ce8.LineSamples(
            control.samples.lon[is_hour],
            control.samples.lat[is_hour],
            control.samples.length_m[is_hour],
        )
        variants = {
            PARENT: Variant(sample_field(parent, field, samples, TARGET, PARENT_RESOLUTION), {})
        }
        for label, bounds in BOXES.items():
            native = crop(tile, bounds)
            y = pixels(parent.lat, native.lat, PARENT_RESOLUTION)
            x = pixels(parent.lon, native.lon, PARENT_RESOLUTION)
            replicated = BathymetryGrid(native.lon, native.lat, parent.elevation_m[np.ix_(y, x)])
            for relief, child in zip(RELIEF, (native, replicated), strict=True):
                boundary = boundary_values(parent, field, child, FINE_RESOLUTION)
                try:
                    solution = solve_boundary(child, boundary)
                except ValueError as exc:
                    raise ValueError(f"{control.event_id} {label} {relief}: {exc}") from exc
                variants[f"{label}_{relief}"] = Variant(
                    sample_field(child, solution, samples, bounds, FINE_RESOLUTION),
                    dict(**replays[control.event_id, label], **seed_counts(boundary)),
                )
                del solution, boundary
        rows.extend(
            dict(
                **row,
                **control.metadata,
                **orientation,
                parent_sha256=REFINEMENT_HASH,
                tile_sha256=TILE_SHA,
            )
            for row in summarize(control.event_id, samples, variants)
        )
    ce8.write_table(output, rows)


def main() -> None:
    """Execute the fixed two-event exploratory comparison."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.source_root, ROOT, args.output)
    print(f"Wrote paired local FMM differences after the 6→6 replay gate → {args.output}")


if __name__ == "__main__":
    main()
