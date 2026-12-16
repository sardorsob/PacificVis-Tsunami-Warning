"""Offline model-to-model screen; probes represent geographic area, not stations."""

from __future__ import annotations

import argparse
import csv
import sys
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import monotonic

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from analysis.story.bathymetry import (  # noqa: E402
    EARTH_RADIUS_M,
    BathymetryGrid,
    FloatArray,
    load_bathymetry,
)
from analysis.story.fast_marching import solve  # noqa: E402
from analysis.story.historical_relief import load_etopo  # noqa: E402
from scripts.story import benchmark_bathymetry as ce8  # noqa: E402

COVERAGE = Path(
    "artifacts/eda/story/contour-coverage/2026-12-16__1704__contour-coverage__84125d5/coverage.csv"
)
COVERAGE_SHA = "1de5168133799cd86134355648422c6af07f1c75ba957f3a73023b361a3336ea"
OUTPUT = Path("artifacts/eda/story/pacific-coverage-v1/models.csv")
EVENT_COUNT = 41
HOLD_COUNT = 4
HORIZON_SECONDS = 30 * 3600
PAIR_KEYS = (
    "common_finite",
    "both_within_30h",
    "gebco_only_within_30h",
    "etopo_only_within_30h",
    "neither_within_30h_common",
)
PAIR_MEANS = ("etopo_minus_gebco_mean_min", "absolute_mean_difference_min")
FIELDS = [
    "event_id",
    "origin_utc",
    "label",
    "latitude",
    "longitude",
    "status",
    "detail",
    *(
        f"{grid}_source_{field}"
        for grid in ("gebco", "etopo")
        for field in ("row", "col", "elevation_m", "state")
    ),
    *(
        f"{key}_{unit}"
        for key in ("gebco_wet", "etopo_wet", "gebco_reachable", "etopo_reachable", *PAIR_KEYS)
        for unit in ("count", "area_km2")
    ),
    *PAIR_MEANS,
]


def probe_axes() -> tuple[FloatArray, FloatArray, FloatArray]:
    """Return coincident grid centers at offset 0.55° and exact stratum areas."""
    lon = np.arange(-180, 180, dtype=np.float64) + 0.55
    lat = np.arange(-90, 90, dtype=np.float64) + 0.55
    edges = np.radians(np.arange(-90, 91, dtype=np.float64))
    row_area_km2 = (EARTH_RADIUS_M / 1000) ** 2 * np.radians(1) * np.diff(np.sin(edges))
    return lon, lat, np.repeat(row_area_km2, len(lon))


def screening_metrics(gebco: FloatArray, etopo: FloatArray, area: FloatArray) -> ce8.Row:
    """Area-weight paired times on all common finite strata, including after 30 h."""
    finite = np.isfinite(gebco) & np.isfinite(etopo)
    g30, e30 = gebco <= HORIZON_SECONDS, etopo <= HORIZON_SECONDS
    masks = (finite, g30 & e30, g30 & ~e30, e30 & ~g30, finite & ~g30 & ~e30)
    metrics: ce8.Row = {}
    for key, mask in zip(PAIR_KEYS, masks, strict=True):
        metrics[f"{key}_count"] = int(mask.sum())
        metrics[f"{key}_area_km2"] = float(area[mask].sum())
    diff = (etopo[finite] - gebco[finite]) / 60
    weights = area[finite]
    metrics[PAIR_MEANS[0]] = float(np.average(diff, weights=weights)) if finite.any() else None
    metrics[PAIR_MEANS[1]] = float(np.average(abs(diff), weights=weights)) if finite.any() else None
    return metrics


def write_checkpoint(output: Path, rows: list[ce8.Row]) -> None:
    """Atomically replace the batch snapshot; a partial write never becomes a CSV."""
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=output.parent,
            prefix=".models-",
            delete=False,
        ) as file:
            temporary = Path(file.name)
            writer = csv.DictWriter(file, fieldnames=FIELDS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        temporary.replace(output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def sample_grid(
    grid: BathymetryGrid,
    lon: FloatArray,
    lat: FloatArray,
    area: FloatArray,
) -> tuple[ce8.Ints, ce8.Ints, int, float]:
    """Require all probe locations to coincide with native pixel centers."""
    y, x = ce8.containing_pixels(grid, np.tile(lon, len(lat)), np.repeat(lat, len(lon)))
    if not (
        np.allclose(grid.lon[x], np.tile(lon, len(lat)), atol=1e-10, rtol=0)
        and np.allclose(grid.lat[y], np.repeat(lat, len(lon)), atol=1e-10, rtol=0)
    ):
        raise ValueError("Geographic strata probes do not coincide with grid centers")
    z = grid.elevation_m[y, x]
    wet = np.isfinite(z) & (z < 0)
    return y, x, int(wet.sum()), float(area[wet].sum())


def run(root: Path, output: Path, budget_seconds: float) -> None:
    """Screen the frozen denominator in order, keeping at most one field in memory."""
    if not 0 < budget_seconds <= 720:
        raise ValueError("Batch budget must be positive and no more than 720 seconds")
    started = monotonic()
    deadline = started + budget_seconds
    if output.exists():
        raise ValueError(f"Screen output already exists: {output}")
    data = (root / COVERAGE).read_bytes()
    if sha256(data).hexdigest() != COVERAGE_SHA:
        raise ValueError("Frozen coverage SHA-256 mismatch")
    frozen = list(csv.DictReader(StringIO(data.decode("utf-8"))))
    holds = [event for event in frozen if event["component_scope"] == "compound_unresolved"]
    if len(frozen) != EVENT_COUNT or len({event["event_id"] for event in frozen}) != EVENT_COUNT:
        raise ValueError("Expected 41 frozen IDs")
    if len(holds) != HOLD_COUNT:
        raise ValueError("Expected four unresolved compound holds")
    rows: list[ce8.Row] = []
    for event in frozen:
        row: ce8.Row = {key: event[key] for key in FIELDS[:5]}
        row["status"] = "compound_hold" if event in holds else "unrun"
        row["detail"] = "no source selection for a compound archive page" if event in holds else ""
        rows.append(row)
    output.parent.mkdir(parents=True, exist_ok=True)
    write_checkpoint(output, rows)
    lon, lat, area = probe_axes()
    grids = {"gebco": load_bathymetry(root, 6), "etopo": load_etopo(root)}
    probes = {key: sample_grid(grid, lon, lat, area) for key, grid in grids.items()}
    for event, row in zip(frozen, rows, strict=True):
        if row["status"] == "compound_hold":
            continue
        if monotonic() >= deadline:
            break
        row["status"] = "running"
        write_checkpoint(output, rows)
        sampled: dict[str, FloatArray] = {}
        failures: list[str] = []
        limited = False
        for key, grid in grids.items():
            y, x, wet_count, wet_area = probes[key]
            sy, sx = ce8.containing_pixels(
                grid,
                np.array([float(event["longitude"])]),
                np.array([float(event["latitude"])]),
            )
            r, c = int(sy[0]), int(sx[0])
            z = float(grid.elevation_m[r, c])
            row.update(
                {
                    f"{key}_source_row": r,
                    f"{key}_source_col": c,
                    f"{key}_source_elevation_m": z if np.isfinite(z) else None,
                    f"{key}_wet_count": wet_count,
                    f"{key}_wet_area_km2": wet_area,
                }
            )
            state = f"{key}_source_state"
            if not np.isfinite(z) or z >= 0:
                row[state] = "nodata" if not np.isfinite(z) else "dry"
                continue
            if monotonic() >= deadline:
                row[state] = "unrun_budget"
                limited = True
                continue
            try:
                field = solve(grid, r, c, "fmm")
                times = field[y, x]
                del field
                if np.any(np.isnan(times) | (times < 0)):
                    raise ValueError("invalid probe travel time")
                sampled[key] = times
                reachable = np.isfinite(times)
                row[f"{key}_reachable_count"] = int(reachable.sum())
                row[f"{key}_reachable_area_km2"] = float(area[reachable].sum())
                row[state] = "wet_solved"
            except (ValueError, RuntimeError, MemoryError) as exc:
                row[state] = "failed"
                failures.append(f"{key}: {exc}")
        if failures:
            row.update(status="failed", detail="; ".join(failures))
        elif limited:
            row.update(
                status="unrun_budget", detail="one or both wet solves not started before budget"
            )
        elif len(sampled) == 2:
            row.update(
                status="complete", **screening_metrics(sampled["gebco"], sampled["etopo"], area)
            )
        else:
            row.update(status="dry_or_nodata_source", detail="paired comparison unavailable")
        write_checkpoint(output, rows)
        print(
            f"{event['event_id']}: {row['status']} ({monotonic() - started:.1f} s)",
            flush=True,
        )
    for row in rows:
        if row["status"] == "unrun":
            row.update(status="unrun_budget", detail="batch budget exhausted")
    write_checkpoint(output, rows)


def main() -> None:
    """Start one bounded offline run in the worktree with the pinned inputs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=ROOT / OUTPUT)
    parser.add_argument("--budget-seconds", type=float, default=690)
    args = parser.parse_args()
    run(args.source_root, args.output, args.budget_seconds)


if __name__ == "__main__":
    main()
