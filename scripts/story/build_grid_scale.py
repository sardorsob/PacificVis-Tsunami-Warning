"""Build a local 2′ versus 6′ ETOPO scale case for one frozen story event."""

import argparse
from pathlib import Path

import numpy as np

from analysis.story.bathymetry import (
    EARTH_RADIUS_M,
    GRAVITY_M_S2,
    haversine_m,
    source_cell,
)
from analysis.story.grid_scale import BLOCK, STATE_NAMES, WET, coarsen, solve_scale
from analysis.story.historical_relief import ETOPO_PATH, ETOPO_SHA256, load_etopo
from scripts.story.audit_grid_pairs import (
    FIELD_RECEIPTS_SHA256,
    _field_counts,  # pyright: ignore[reportPrivateUsage]
    _receipts,  # pyright: ignore[reportPrivateUsage]
    _require_digest,  # pyright: ignore[reportPrivateUsage]
    _validate_axes,  # pyright: ignore[reportPrivateUsage]
)
from scripts.story.benchmark_bathymetry import Row, write_table
from scripts.story.retain_travel import FIELDS, INVENTORY, MODELS, check_field, cohort, digest
from scripts.story.torres_depth_test import source_component

PILOT_EVENT = "us10006jbi"


def build(grid_root: Path, out: Path, event_id: str = PILOT_EVENT) -> Row:
    """Verify the selected native field and write a new scale grid and source receipt."""
    if out.exists():
        raise ValueError("output directory must be new")
    events = cohort()
    if event_id not in events:
        raise ValueError(f"Event not in frozen cohort: {event_id}")
    event = events[event_id]
    receipt = _receipts(events)[event_id, "etopo"]
    if receipt["grid_sha256"] != ETOPO_SHA256:
        raise ValueError("Native receipt does not match pinned ETOPO relief")
    axes = FIELDS / "etopo.npz"
    _require_digest(axes, receipt["axes_sha256"])
    native = load_etopo(grid_root)
    x, y = float(event["longitude"]), float(event["latitude"])
    nr, nc = source_cell(native, x, y)
    native_lon, native_lat = float(native.lon[nc]), float(native.lat[nr])
    native_offset = float(haversine_m(x, y, native_lon, native_lat))
    native_elevation = float(native.elevation_m[nr, nc])
    if (
        (nr, nc) != (int(event["etopo_source_row"]), int(event["etopo_source_col"]))
        or native_lon != float(receipt["cell_lon"])
        or native_lat != float(receipt["cell_lat"])
        or native_elevation != float(receipt["elevation_m"])
        or not np.isclose(native_offset, float(receipt["offset_m"]), rtol=1e-12, atol=1e-8)
    ):
        raise ValueError(f"Native source registration mismatch: {event_id}")
    nodata = np.isnan(native.elevation_m)
    native_wet = np.isfinite(native.elevation_m) & (native.elevation_m < 0)
    _validate_axes(axes, native, native_wet, nodata)
    native_seconds = FIELDS / f"{event_id}-etopo.npy"
    native_finite, native_count = _field_counts(native_seconds, native_wet, nr, nc, receipt)
    native_wet_count = int(native_wet.sum())
    coarse, state = coarsen(native)
    del native, native_wet, nodata
    expected_lon = -180 + (np.arange(3600) + 0.5) / 10
    expected_lat = -90 + (np.arange(1800) + 0.5) / 10
    if not (
        state.shape == (1800, 3600)
        and np.allclose(coarse.lon, expected_lon, rtol=0, atol=1e-10)
        and np.allclose(coarse.lat, expected_lat, rtol=0, atol=1e-10)
    ):
        raise ValueError("Coarsened grid does not match the global 6′ pixel centers")

    r, c = nr // BLOCK, nc // BLOCK
    source_state = STATE_NAMES[int(state[r, c])]
    lon, lat = float(coarse.lon[c]), float(coarse.lat[r])
    offset = float(haversine_m(x, y, lon, lat))
    field = solve_scale(coarse, state, x, y, (nr, nc))
    counts = np.bincount(state.ravel(), minlength=len(STATE_NAMES))
    finite = 0
    if field is not None:
        wet = state == WET
        check_field(field, wet, r, c)
        reachable = np.isfinite(field)
        if not np.array_equal(reachable, source_component(coarse.elevation_m, (r, c))):
            raise ValueError(f"FMM reachability differs from independent connectivity: {event_id}")
        finite = int(reachable.sum())

    out.mkdir(exist_ok=False, parents=True)
    grid_path = out / "etopo6.npz"
    np.savez(grid_path, lon=coarse.lon, lat=coarse.lat, elevation_m=coarse.elevation_m, state=state)
    seconds_path = out / f"{event_id}-etopo6.npy"
    if field is not None:
        np.save(seconds_path, field, allow_pickle=False)
    row: Row = dict(
        event_id=event_id,
        origin_utc=event["origin_utc"],
        longitude=x,
        latitude=y,
        native_grid_path=ETOPO_PATH.as_posix(),
        native_grid_sha256=ETOPO_SHA256,
        native_axes_sha256=receipt["axes_sha256"],
        native_seconds_path=native_seconds.name,
        native_seconds_sha256=receipt["seconds_sha256"],
        field_receipts_sha256=FIELD_RECEIPTS_SHA256,
        native_inventory_sha256=INVENTORY,
        models_sha256=MODELS,
        native_source_row=nr,
        native_source_col=nc,
        native_cell_lon=native_lon,
        native_cell_lat=native_lat,
        native_offset_m=native_offset,
        native_elevation_m=native_elevation,
        native_source_wet=True,
        native_cells=native_count,
        native_wet_cells=native_wet_count,
        native_finite=native_finite,
        native_wet_without_finite_seconds=native_wet_count - native_finite,
        grid_path=grid_path.name,
        grid_sha256=digest(grid_path),
        seconds_path=seconds_path.name if field is not None else "NA",
        seconds_sha256=digest(seconds_path) if field is not None else "NA",
        seconds_units="s since event origin",
        seconds_dtype="float64",
        resolution_arcmin=6,
        registration="pixel centers; south-first; west-to-east",
        crs="geographic lon/lat; WGS84 assumed for display",
        vertical_reference="unknown",
        source_row=r,
        source_col=c,
        cell_lon=lon,
        cell_lat=lat,
        offset_m=offset,
        offset_change_m=offset - native_offset,
        elevation_m=float(coarse.elevation_m[r, c]) if field is not None else "NA",
        source_state=source_state,
        status="solved" if field is not None else "rejected_source",
        rejection_reason="none" if field is not None else f"source block is {source_state}",
        solver="fmm",
        earth_radius_m=EARTH_RADIUS_M,
        gravity_m_s2=GRAVITY_M_S2,
        periodic_longitude=True,
        connectivity_verified=field is not None,
        cells=int(state.size),
        wet_cells=int(counts[0]),
        dry_cells=int(counts[1]),
        mixed_cells=int(counts[2]),
        missing_cells=int(counts[3]),
        finite=finite,
        wet_without_finite_seconds=int(counts[0]) - finite if field is not None else "NA",
    )
    write_table(out / "sources.csv", [row])
    return row


def main() -> None:
    """Build one case; never overwrite an existing run."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grid-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--event", default=PILOT_EVENT)
    args = parser.parse_args()
    try:
        row = build(args.grid_root, args.out, args.event)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Grid scale build rejected: {exc}\n")
    print(f"{row['event_id']}: {row['status']}; {row['finite']:,} finite coarse cells")


if __name__ == "__main__":
    main()
