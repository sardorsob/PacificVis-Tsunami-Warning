"""Audit product disagreement on the frozen 1° strata, without solving."""

import argparse
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from analysis.story.bathymetry import BathymetryGrid, FloatArray
from analysis.story.grid_gaps import summarize, tally
from scripts.story.audit_grid_pairs import (
    FIELD_RECEIPTS_SHA256,
    _receipts,  # pyright: ignore[reportPrivateUsage]
    _require_digest,  # pyright: ignore[reportPrivateUsage]
)
from scripts.story.benchmark_bathymetry import Row, coastal_pixels, write_table
from scripts.story.retain_travel import FIELDS, MODELS, cohort
from scripts.story.travel_probes import probe_axes, sample_grid

PILOT_EVENT = "us10006jbi"
A_GRID, B_GRID = "etopo", "gebco"


def probe_product(
    lon: FloatArray,
    lat: FloatArray,
    wet: NDArray[np.bool_],
    missing: NDArray[np.bool_],
    seconds: FloatArray,
    probe_lon: FloatArray,
    probe_lat: FloatArray,
    area: FloatArray,
) -> tuple[FloatArray, Row]:
    """Sample coincident centers, preserving dry, missing, and unreachable wet."""
    # sample_grid only needs a signed wetness proxy, not native relief depths.
    y, x, wet_count, wet_area = sample_grid(
        BathymetryGrid(lon, lat, np.where(wet, -1.0, 0.0)), probe_lon, probe_lat, area
    )
    samples = seconds[y, x]
    probe_wet, probe_missing = wet[y, x], missing[y, x]
    finite = np.isfinite(samples)
    if np.any(probe_wet & probe_missing) or np.any(finite & ~probe_wet):
        raise ValueError("Inconsistent probe times or masks")
    coast = coastal_pixels(wet, y, x)
    row: Row = {"wet_count": wet_count, "wet_area_km2": wet_area}
    for key, mask in (
        ("dry", ~(probe_wet | probe_missing)),
        ("missing", probe_missing),
        ("wet_reachable", probe_wet & finite),
        ("wet_unreachable", probe_wet & ~finite),
        ("coastal_wet", coast),
        ("open_wet", probe_wet & ~coast),
    ):
        tally(row, key, mask, area)
    return samples, row


def audit(event_id: str, fields: Path = FIELDS) -> Row:
    """Open only the pinned product fields and check legacy screening results."""
    events = cohort()
    if event_id not in events:
        raise ValueError(f"Event is not in the frozen grid cohort: {event_id}")
    event = events[event_id]
    receipts = _receipts(events)
    probe_lon, probe_lat, area = probe_axes()
    row: Row = dict(
        event_id=event_id,
        origin_utc=event["origin_utc"],
        longitude=float(event["longitude"]),
        latitude=float(event["latitude"]),
        pair="product",
        a_grid=A_GRID,
        b_grid=B_GRID,
        sign="B minus A",
        probe_contract="1-degree geographic strata; offset +0.55 degrees; spherical areas",
        field_receipts_sha256=FIELD_RECEIPTS_SHA256,
        screening_models_sha256=MODELS,
    )
    samples: dict[str, FloatArray] = {}
    references: dict[str, tuple[str, int]] = {}
    for side, grid in (("a", A_GRID), ("b", B_GRID)):
        receipt = receipts[(event_id, grid)]
        axes, field = fields / f"{grid}.npz", fields / f"{event_id}-{grid}.npy"
        _require_digest(axes, receipt["axes_sha256"])
        _require_digest(field, receipt["seconds_sha256"])
        with np.load(axes, allow_pickle=False) as saved:
            lon, lat, wet, missing = (saved[name] for name in ("lon", "lat", "wet", "nodata"))
        seconds: FloatArray = np.load(field, mmap_mode="r", allow_pickle=False)
        if (
            seconds.dtype != np.float64
            or seconds.shape != wet.shape
            or seconds.shape != missing.shape
            or seconds.shape != (lat.size, lon.size)
            or seconds.size != int(receipt["cells"])
            or wet.dtype != np.bool_
            or missing.dtype != np.bool_
        ):
            raise ValueError(f"Unexpected retained field or axes: {event_id}/{grid}")
        times, stats = probe_product(lon, lat, wet, missing, seconds, probe_lon, probe_lat, area)
        samples[side] = times
        row.update({f"{side}_{name}": value for name, value in stats.items()})
        for name in ("grid_sha256", "axes_sha256", "seconds_sha256"):
            row[f"{side}_{name}"] = receipt[name]
        for name, previous in (("wet", "wet"), ("wet_reachable", "reachable")):
            for unit in ("count", "area_km2"):
                references[f"{side}_{name}_{unit}"] = (f"{grid}_{previous}_{unit}", 1)
        del seconds, wet, missing

    row.update(summarize(samples["a"], samples["b"], area))
    for name, previous in (
        ("both_finite", "common_finite"),
        ("both_within_30h", "both_within_30h"),
        ("a_only_within_30h", "etopo_only_within_30h"),
        ("b_only_within_30h", "gebco_only_within_30h"),
        ("both_finite_neither_within_30h", "neither_within_30h_common"),
    ):
        for unit in ("count", "area_km2"):
            references[f"{name}_{unit}"] = (f"{previous}_{unit}", 1)
    references["signed_mean_min"] = ("etopo_minus_gebco_mean_min", -1)
    references["absolute_mean_min"] = ("absolute_mean_difference_min", 1)
    for name, (previous, direction) in references.items():
        value, target = row[name], direction * float(event[previous])
        close = (
            value == target if name.endswith("_count")
            else isinstance(value, (int, float))
            and np.isclose(value, target, rtol=1e-12, atol=1e-10)
        )
        if not close:
            raise ValueError(f"Frozen screening mismatch: {event_id}/{name}: {value} != {target}")
    return row


def main() -> None:
    """Write a single verified product row to a new local output directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", default=PILOT_EVENT)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("output directory must be new")
    try:
        row = audit(args.event)
        args.out.mkdir(parents=True)
        write_table(args.out / "product.csv", [row])
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Grid product audit rejected: {exc}\n")
    print(f"Wrote product disagreement for {args.event}: {row['total_count']} geographic strata")


if __name__ == "__main__":
    main()
