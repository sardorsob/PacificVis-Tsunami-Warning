"""Compare fixed-scope Torres depth changes, not wet topology or arrival truth."""

from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from hashlib import sha256
from io import StringIO
from math import isclose
from pathlib import Path
from typing import cast

import numpy as np
from numpy.typing import NDArray
from scipy.ndimage import (  # pyright: ignore[reportMissingTypeStubs]
    label,  # pyright: ignore[reportUnknownVariableType]
)

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from analysis.story.bathymetry import (  # noqa: E402
    EARTH_RADIUS_M,
    REFINEMENT_HASH,
    BathymetryGrid,
    FloatArray,
    load_bathymetry,
)
from analysis.story.fast_marching import solve  # noqa: E402
from analysis.story.historical_relief import ETOPO_SHA256, load_etopo  # noqa: E402
from scripts.story import benchmark_bathymetry as ce8  # noqa: E402
from scripts.story import nested_australia as ce13  # noqa: E402
from scripts.story.compare_noaa_routing import source_at  # noqa: E402

BOX = (140, 144, -11, -9)
HOURS = range(15, 31)
BASELINE = Path("artifacts/eda/story/noaa-routing-v1/baseline/slices.csv")
BASELINE_SHA = "5361e9b1f5e3c6024ed762a69fce067ba13c97daa92f5fea16b5d4df9522ccfc"
type Bools = NDArray[np.bool_]


def swap_depths(fine: BathymetryGrid, coarse: BathymetryGrid) -> tuple[BathymetryGrid, ce8.Row]:
    """Repeat aligned GEBCO6 pixels over 3×3 ETOPO2, only where both are wet."""
    west, east, south, north = BOX
    r0, r1 = (int(np.searchsorted(fine.lat, v)) for v in (south, north))
    c0, c1 = (int(np.searchsorted(fine.lon, v)) for v in (west, east))
    g0, g1 = (int(np.searchsorted(coarse.lat, v)) for v in (south, north))
    h0, h1 = (int(np.searchsorted(coarse.lon, v)) for v in (west, east))
    rows, cols = (north - south) * 10, (east - west) * 10
    if (
        (g1 - g0, h1 - h0) != (rows, cols)
        or (r1 - r0, c1 - c0) != (3 * rows, 3 * cols)
        or not np.allclose(
            fine.lat[r0:r1].reshape(rows, 3).mean(1), coarse.lat[g0:g1], atol=1e-10, rtol=0
        )
        or not np.allclose(
            fine.lon[c0:c1].reshape(cols, 3).mean(1), coarse.lon[h0:h1], atol=1e-10, rtol=0
        )
    ):
        raise ValueError("The fixed Torres box is not aligned at ETOPO2 and GEBCO6 pixel centers")
    block = np.s_[r0:r1, c0:c1]
    native = fine.elevation_m[block]
    repeated = coarse.elevation_m[g0:g1, h0:h1].repeat(3, axis=0).repeat(3, axis=1)
    eligible = ce13.wet(native) & ce13.wet(repeated)
    change = eligible & (native != repeated)
    if not change.any():
        raise ValueError("No depth differences in the fixed wet intersection")
    elevation = fine.elevation_m.copy()
    local = elevation[block]
    local[change] = repeated[change]
    if not np.array_equal(ce13.wet(native), ce13.wet(local)):
        raise ValueError("Depth substitution changed the native wet mask")
    for r in range(0, len(fine.lat), 64):
        span = slice(r, r + 64)
        before = fine.elevation_m[span]
        after = elevation[span]
        differences = (before != after) & ~(np.isnan(before) & np.isnan(after))
        expected = np.zeros_like(differences)
        a, b = max(r, r0), min(r + len(before), r1)
        if a < b:
            expected[a - r : b - r, c0:c1] = change[a - r0 : b - r0]
        if not np.array_equal(differences, expected):
            raise ValueError("Unexpected relief change outside the intended cells")
    delta = native[change] - repeated[change]
    lat = np.radians(fine.lat[r0:r1])
    step = np.radians(2 / 60)
    cell_area = EARTH_RADIUS_M**2 * step * (np.sin(lat + step / 2) - np.sin(lat - step / 2))
    stats: ce8.Row = dict(
        west_deg=west,
        east_deg=east,
        south_deg=south,
        north_deg=north,
        eligible_cells=int(eligible.sum()),
        changed_cells=int(change.sum()),
        changed_area_km2=float(np.dot(change.sum(axis=1), cell_area) / 1e6),
        min_depth_change_m=float(delta.min()),
        max_depth_change_m=float(delta.max()),
        mean_depth_change_m=float(delta.mean()),
        etopo_sha256=ETOPO_SHA256,
        gebco_sha256=REFINEMENT_HASH,
    )
    return BathymetryGrid(fine.lon, fine.lat, elevation), stats


def source_component(elevation: FloatArray, source: tuple[int, int]) -> Bools:
    """Independent four-neighbor component with longitudinal seam unions only."""
    wet = ce13.wet(elevation)
    if not wet[source]:
        raise ValueError("Source component requires a wet source")
    # ndimage defaults to a 4-neighbor cross for a two-dimensional array.
    labels, count = cast(tuple[NDArray[np.int32], int], label(wet))
    seam: dict[int, set[int]] = defaultdict(set)
    for west, east in zip(labels[:, 0], labels[:, -1], strict=True):
        if west > 0 and east > 0 and west != east:
            seam[int(west)].add(int(east))
            seam[int(east)].add(int(west))
    selected = np.zeros(count + 1, dtype=bool)
    origin = int(labels[source])
    selected[origin] = True
    pending = [origin]
    while pending:
        for neighbor in seam[pending.pop()]:
            if not selected[neighbor]:
                selected[neighbor] = True
                pending.append(neighbor)
    return selected[labels]


def checked_samples(
    grid: BathymetryGrid,
    source: tuple[int, int],
    component: Bools,
    y: ce8.Ints,
    x: ce8.Ints,
) -> FloatArray:
    """Solve one field and verify its full reachability against independent labeling."""
    field = solve(grid, *source, "fmm")
    for r in range(0, len(grid.lat), 64):
        block = field[r : r + 64]
        if np.any(np.isnan(block) | (block < 0)) or not np.array_equal(
            np.isfinite(block), component[r : r + 64]
        ):
            raise ValueError("FMM reachability disagrees with independent periodic wet component")
    return field[y, x] / 60


def summarize(
    control: ce8.Control,
    y: ce8.Ints,
    x: ce8.Ints,
    z: FloatArray,
    connected: Bools,
    before: FloatArray,
    after: FloatArray,
) -> list[ce8.Row]:
    """Exhaustive disjoint support plus paired, length-weighted minute statistics."""
    finite_z = np.isfinite(z)
    statuses = dict(
        finite=connected,
        dry=finite_z & (z >= 0),
        disconnected=ce13.wet(z) & ~connected,
        nodata=~finite_z,
    )
    if (
        not np.array_equal(np.sum(list(statuses.values()), axis=0), np.ones(len(z)))
        or not np.array_equal(np.isfinite(before), connected)
        or not np.array_equal(np.isfinite(after), connected)
    ):
        raise ValueError("Midpoint support/status indicators do not reconcile")
    samples = control.samples
    region = ce13.within(samples.lon, samples.lat, ce13.TARGET)
    masks = [(str(hour), region & (control.hour == hour)) for hour in HOURS]
    masks.append(("15-30_pooled", region & np.isin(control.hour, list(HOURS))))
    pixels = np.column_stack((y, x))
    results: list[ce8.Row] = []
    for hour_label, take in masks:
        length = samples.length_m[take]
        residual = 60 * control.hour[take]
        matched = connected[take]
        row: ce8.Row = dict(event_id=control.event_id, hour=hour_label)
        for status, mask in {"total": np.ones(len(z), dtype=bool), **statuses}.items():
            combined = take & mask
            row[f"{status}_count"] = int(combined.sum())
            row[f"{status}_length_km"] = float(samples.length_m[combined].sum() / 1000)
            row[f"{status}_unique_target_cells"] = len(np.unique(pixels[combined], axis=0))
        for name, difference in (
            ("native", before[take] - residual),
            ("substituted", after[take] - residual),
            ("shift", after[take][matched] - before[take][matched]),
        ):
            stats = ce8.residual_stats(
                difference,
                length[matched] if name == "shift" else length,
                matched[matched] if name == "shift" else matched,
            )
            for field in ("signed_mean_min", "mae_min", "p90_absolute_min"):
                row[f"{name}_{field}"] = stats[field]
        results.append(row)
    return results


def check_parity(control: ce8.Control, native: FloatArray, baseline: list[dict[str, str]]) -> None:
    """Require the regional ETOPO app individual 30 h CE15 receipt to replay."""
    reference = [
        row
        for row in baseline
        if (row["event_id"], row["slice"], row["grid"], row["scenario"], row["support"])
        == (control.event_id, "northern_australia_30h", "etopo2v2c_2min", "app", "individual")
    ]
    if len(reference) != 1:
        raise ValueError("Expected one committed CE15 regional parity row per event")
    samples = control.samples
    choice = (control.hour == 30) & ce13.within(samples.lon, samples.lat, ce13.TARGET)
    checked = ce8.residual_stats(
        native[choice] - 1800, samples.length_m[choice], np.isfinite(native[choice])
    )
    for field, value in checked.items():
        old = reference[0][field]
        if field.startswith("sample_count"):
            same = value == int(old)
        else:
            same = (old == "NA" and value is None) or (
                old != "NA"
                and isinstance(value, (int, float))
                and isclose(float(value), float(old), rel_tol=0, abs_tol=1e-6)
            )
        if not same:
            raise ValueError(f"CE15 parity failed: {control.event_id} {field}")


def run(source_root: Path, output: Path) -> None:
    """Process fields sequentially and write tables only after every check passes."""
    if output.exists():
        raise ValueError("--output-dir must be new")
    reference = (ROOT / BASELINE).read_bytes()
    if sha256(reference).hexdigest() != BASELINE_SHA:
        raise ValueError("Committed CE15 parity reference SHA-256 mismatch")
    receipt = list(csv.DictReader(StringIO(reference.decode("utf-8"))))
    controls = [
        c
        for c in ce8.load_controls(source_root, ROOT / ce8.EVENTS, "evaluation")
        if c.event_id in ce13.EVENTS
    ]
    if sorted(c.event_id for c in controls) != sorted(ce13.EVENTS):
        raise ValueError("Expected both fixed CE13 events")
    grid = load_etopo(ROOT)
    substituted, footprint = swap_depths(grid, load_bathymetry(ROOT, 6))
    rows: list[ce8.Row] = []
    sources: list[ce8.Row] = []
    for control in controls:
        source = source_at(grid, control.source_lon, control.source_lat)
        cell = source.row, source.col
        if not source.wet or substituted.elevation_m[cell] != grid.elevation_m[cell]:
            raise ValueError("USGS source pixel is dry or altered")
        component = source_component(grid.elevation_m, cell)
        y, x = ce8.containing_pixels(grid, control.samples.lon, control.samples.lat)
        native = checked_samples(grid, cell, component, y, x)
        check_parity(control, native, receipt)
        changed = checked_samples(substituted, cell, component, y, x)
        rows.extend(
            summarize(control, y, x, grid.elevation_m[y, x], component[y, x], native, changed)
        )
        sources.append(
            dict(
                event_id=control.event_id,
                source_lon=source.lon,
                source_lat=source.lat,
                source_row=source.row,
                source_col=source.col,
                source_depth_m=source.depth_m,
                reachable_cells_both=int(component.sum()),
                ce15_parity=True,
                ce15_slices_sha256=BASELINE_SHA,
            )
        )
        del component
    output.mkdir(parents=True, exist_ok=False)
    ce8.write_table(output / "regional-hour.csv", rows)
    ce8.write_table(output / "footprint.csv", [footprint])
    ce8.write_table(output / "sources.csv", sources)


def main() -> None:
    """Run one predeclared offline depth-only comparison."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    run(args.source_root, args.output_dir)


if __name__ == "__main__":
    main()
