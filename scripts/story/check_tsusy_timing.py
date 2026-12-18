"""Offline conditional model checks, never observed times or atlas inputs."""

from __future__ import annotations

import argparse
import csv
import io
import json
from pathlib import Path
from typing import Any

import h5py  # pyright: ignore[reportMissingTypeStubs]
import numpy as np
from numpy.typing import NDArray

from analysis.story.bathymetry import (
    GRAVITY_M_S2,
    BathymetryGrid,
    haversine_m,
    load_bathymetry,
    source_cell,
)
from analysis.story.fast_marching import solve
from scripts.story.preview_tsusy import verified
from scripts.story.screen_pacific_observations import COMPOUND_EVENTS
from scripts.story.screen_tsusy import GRID_SHAPE, RAW, ROOT, STEP, STORY, FloatArray

INVENTORY = "f2cda572d3a7faa475b53ca61be90997f3ad381d57bca57b70e84d63b45e5ce3"
ATLAS = "1ec0d8ad3e4f570c87a6c681ae067ecc57ca16ca15e22cdd911df95a81985986"
type Values = dict[str, float | int | str]


def native_sample(grid: FloatArray, west: float, lon: FloatArray, lat: FloatArray) -> FloatArray:
    """Sample in native lon,lat order without inventing support in missing cells."""
    if grid.shape != GRID_SHAPE or np.any(np.abs(lat) > 77.6):
        raise ValueError("unexpected registration")
    x = np.rint((lon - west) / STEP).astype(int) % grid.shape[0]
    y = np.rint((lat + 77.6) / STEP).astype(int)
    v = grid[x, y]
    return np.where(np.isfinite(v) & (v >= 0), v, np.nan)


def strata(
    distance_km: FloatArray, fine: FloatArray, coarse: FloatArray, lon: FloatArray, lat: FloatArray
) -> dict[str, NDArray[np.bool_]]:
    """Mutually exclusive distance/depth strata plus one overlapping geographic box."""
    near = distance_km < 500
    shallow = (~near) & (np.minimum(fine, coarse) < 200)
    deep = (~near) & (np.minimum(fine, coarse) >= 2000)
    return {
        "all": np.ones_like(near),
        "near": near,
        "shallow": shallow,
        "deep": deep,
        "intermediate": ~(near | shallow | deep),
        "north_australia": (lon >= 120) & (lon <= 150) & (lat >= -25) & (lat <= -8),
    }


def metrics(levels: FloatArray, fine: FloatArray, coarse: FloatArray, ruler: FloatArray) -> Values:
    """Reference arrays in seconds; IH hours are a hypothesis, not a time conversion."""
    valid = np.isfinite(levels) & (levels >= 0)
    ref = (fine >= 0) & (fine <= 86400) & (coarse >= 0) & (coarse <= 86400)
    use = valid & ref
    row: Values = dict(
        lattice_n=len(levels),
        ih_n=int(valid.sum()),
        reference_n=int(ref.sum()),
        paired_n=int(use.sum()),
        ih_outside_n=int((valid & ~ref).sum()),
    )

    def quantile(x: FloatArray, q: float = 0.5) -> float | str:
        return round(float(np.quantile(x, q)), 4) if x.size else "unknown"

    ih = levels[use] * 60
    a, b = fine[use] / 60, coarse[use] / 60
    delta = ih - a
    row.update(
        signed_median_min=quantile(delta),
        abs_median_min=quantile(np.abs(delta)),
        abs_p90_min=quantile(np.abs(delta), 0.9),
        coarse_abs_median_min=quantile(np.abs(ih - b)),
        fmm_abs_median_min=quantile(np.abs(a - b)),
        ruler_abs_median_min=quantile(np.abs(ih - ruler[use] / 60)),
    )
    return row


def lattice() -> tuple[FloatArray, FloatArray]:
    """Common one-degree centers; no pole or duplicate seam samples."""
    x, y = np.meshgrid(np.arange(-179.5, 180), np.arange(-59.5, 60))
    return x.ravel(), y.ravel()


def indices(minutes: int) -> tuple[NDArray[np.int64], NDArray[np.int64]]:
    """Exact pixel boundaries; favor east and north rather than binary rounding."""
    x, y = lattice()
    return ((y + 90) * 60 // minutes).astype(np.int64), ((x + 180) * 60 // minutes).astype(np.int64)


def seed_status(eid: str, grids: tuple[BathymetryGrid, BathymetryGrid], x: float, y: float) -> str:
    """Do not relocate a dry source or combine separate source clocks."""
    if eid in COMPOUND_EVENTS:
        return "compound_hold"
    if eid == "usp0008rpa":
        return "slump_hold"
    blocked: list[str] = []
    for res, grid in zip((6, 10), grids, strict=True):
        try:
            source_cell(grid, x, y)
        except ValueError as exc:
            if "dry or NoData" not in str(exc):
                raise
            blocked.append(str(res))
    return "dry_or_missing_" + "_".join(blocked) if blocked else "paired"


def compare() -> list[Values]:
    """Match the two reference calculations and one ruler to the same locations."""
    inventory = verified(STORY / "animation-recovery-v1/native-grids.csv", INVENTORY)
    rows = list(csv.DictReader(inventory.decode().splitlines()))
    index = json.loads(verified(ROOT / "app/demo-public/data/events.json", ATLAS))
    events = {e["event_id"]: e for e in index["events"] if not e["layers"]}
    if len(rows) != 41 or set(events) != {r["event_id"] for r in rows}:
        raise ValueError("unexpected event set")
    grids = (load_bathymetry(ROOT, 6), load_bathymetry(ROOT, 10))
    positions = (indices(6), indices(10))
    fine, coarse = (-g.elevation_m[pos] for g, pos in zip(grids, positions, strict=True))
    lon, lat = lattice()
    output: list[Values] = []
    for row in rows:
        if row["status"] != "native_research_only":
            continue
        eid = row["event_id"]
        event = events[eid]
        x, y = event["longitude"], event["latitude"]
        state = seed_status(eid, grids, x, y)
        payload = verified(RAW / f"{eid}.nc", row["grid_sha256"])
        with h5py.File(io.BytesIO(payload), "r") as f:
            src: Any = f
            sample = native_sample(src["TTT"][:], float(src["longitude"][0]), lon, lat)
        distance = haversine_m(lon, lat, x, y)
        ruler = distance / np.sqrt(4000 * GRAVITY_M_S2)
        groups = strata(distance / 1000, fine, coarse, lon, lat)
        if state == "paired":
            a, b = (
                solve(g, *source_cell(g, x, y), "fmm")[pos]
                for g, pos in zip(grids, positions, strict=True)
            )
        else:
            a = b = np.full(lon.shape, np.inf)
        for name, mask in groups.items():
            values = metrics(sample[mask], a[mask], b[mask], ruler[mask])
            if state != "paired":
                for k in ("reference_n", "paired_n", "ih_outside_n"):
                    values[k] = "unknown"
            output.append(dict(event_id=eid, seed_status=state, stratum=name, **values))
        print(eid, state, flush=True)
    if len(output) != 33 * 6:
        raise ValueError("unexpected comparison cohort")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    out = parser.parse_args().output
    rows = compare()
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
