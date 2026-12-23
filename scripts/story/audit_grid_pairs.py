"""Inventory the pinned native FMM inputs for the eight local grid comparisons."""

import argparse
import csv
from hashlib import sha256
from math import isclose
from pathlib import Path
from shutil import disk_usage

import numpy as np
from numpy.typing import NDArray

from analysis.story.bathymetry import (
    GEBCO_ROOT,
    REFINEMENT_HASH,
    BathymetryGrid,
    FloatArray,
    haversine_m,
    load_bathymetry,
    source_cell,
)
from analysis.story.historical_relief import ETOPO_PATH, ETOPO_SHA256, load_etopo
from scripts.story.benchmark_bathymetry import Row, write_table
from scripts.story.preview_tsusy import verified
from scripts.story.retain_travel import (
    FIELDS,
    INVENTORY,
    MODELS,
    STORY,
    check_field,
    cohort,
    digest,
)
from scripts.story.travel_probes import probe_axes

FIELD_RECEIPTS = STORY / "travel-time-v1/fields.csv"
FIELD_RECEIPTS_SHA256 = "c00abed968f799a689e366937a6157659bf7419e2c5faca970a7f76e4346dc8a"
PRODUCTS = (
    ("gebco", "GEBCO 2025", 6, GEBCO_ROOT / "earth_gebco_06m_p.grd", REFINEMENT_HASH),
    ("etopo", "ETOPO2v2c", 2, ETOPO_PATH, ETOPO_SHA256),
)
SCALE_BLOCK = 3
MIN_INVENTORY_FREE_BYTES = 1024 * 1024


def _require_digest(path: Path, expected: str) -> None:
    """Read only the specified snapshot and report the precise rejected input."""
    if path.resolve() != path.parent.resolve() / path.name or not path.is_file():
        raise ValueError(f"Missing or unexpected retained input: {path.name}")
    if digest(path) != expected:
        raise ValueError(f"SHA-256 mismatch: {path.name}")


def _receipts(events: dict[str, dict[str, str]]) -> dict[tuple[str, str], dict[str, str]]:
    """Require exactly one receipt for each known event and each native grid."""
    data = verified(FIELD_RECEIPTS, FIELD_RECEIPTS_SHA256)
    receipts: dict[tuple[str, str], dict[str, str]] = {}
    for row in csv.DictReader(data.decode("utf-8").splitlines()):
        identity = (row["event_id"], row["grid"])
        if identity in receipts:
            raise ValueError(f"duplicate field receipt: {identity}")
        receipts[identity] = row
    if len(events) != 8 or receipts.keys() != {(eid, p[0]) for eid in events for p in PRODUCTS}:
        raise ValueError("incomplete or unexpected grid pair membership")
    if len({row["seconds_sha256"] for row in receipts.values()}) != 16:
        raise ValueError("duplicate native field SHA-256")
    for (eid, key), row in receipts.items():
        event = events[eid]
        if row["origin_utc"] != event["origin_utc"]:
            raise ValueError(f"origin mismatch: {eid}/{key}")
        if any(float(row[axis]) != float(event[axis]) for axis in ("longitude", "latitude")):
            raise ValueError(f"coordinates mismatch: {eid}/{key}")
    return receipts


def _validate_axes(
    axes: Path, grid: BathymetryGrid, wet: NDArray[np.bool_], nodata: NDArray[np.bool_]
) -> None:
    """Require exact coordinate order, registration and masks from reopened relief."""
    expected = dict(lon=grid.lon, lat=grid.lat, wet=wet, nodata=nodata)
    with np.load(axes, allow_pickle=False) as saved:
        if sorted(saved.files) != sorted(expected) or any(
            not np.array_equal(saved[name], values) for name, values in expected.items()
        ):
            raise ValueError(f"axis or mask mismatch: {axes.name}")


def _field_counts(
    path: Path, wet: NDArray[np.bool_], y: int, x: int, receipt: dict[str, str]
) -> tuple[int, int]:
    """Check field invariants against the independently reopened wet mask."""
    _require_digest(path, receipt["seconds_sha256"])
    field: FloatArray = np.load(path, mmap_mode="r", allow_pickle=False)
    try:
        check_field(field, wet, y, x)
    except ValueError as exc:
        raise ValueError(f"{path.name}: {exc}") from exc
    finite = int(np.count_nonzero(np.isfinite(field)))
    if finite != int(receipt["finite"]) or field.size != int(receipt["cells"]):
        raise ValueError(f"field count mismatch: {path.name}")
    return finite, field.size


def audit(grid_root: Path, fields: Path) -> list[Row]:
    """Reopen, verify, and account for the full native fields without solving."""
    events = cohort()
    receipts = _receipts(events)
    # Freeze the existing 1° strata before reading any per-event times.
    lon, lat, area = probe_axes()
    probes_sha = sha256(b"".join(a.astype("<f8").tobytes() for a in (lon, lat, area))).hexdigest()
    rows: list[Row] = []
    for key, version, arcmin, relief_path, relief_hash in PRODUCTS:
        axes = fields / f"{key}.npz"
        axis_hash = receipts[(next(iter(events)), key)]["axes_sha256"]
        if any(
            receipts[(eid, key)]["axes_sha256"] != axis_hash
            or receipts[(eid, key)]["grid_sha256"] != relief_hash
            for eid in events
        ):
            raise ValueError(f"inconsistent axis or relief pins: {key}")
        _require_digest(axes, axis_hash)
        grid = load_bathymetry(grid_root, arcmin) if key == "gebco" else load_etopo(grid_root)
        wet = np.isfinite(grid.elevation_m) & (grid.elevation_m < 0)
        nodata = np.isnan(grid.elevation_m)
        _validate_axes(axes, grid, wet, nodata)
        wet_count, nodata_count = int(wet.sum()), int(nodata.sum())
        for eid, event in sorted(events.items()):
            receipt = receipts[(eid, key)]
            x, y = (float(event[axis]) for axis in ("longitude", "latitude"))
            try:
                r, c = source_cell(grid, x, y)
            except ValueError as exc:
                raise ValueError(f"source rejected: {eid}/{key}: {exc}") from exc
            cell_lon, cell_lat = float(grid.lon[c]), float(grid.lat[r])
            elevation = float(grid.elevation_m[r, c])
            offset = float(haversine_m(x, y, cell_lon, cell_lat))
            if (
                (r, c) != (int(event[f"{key}_source_row"]), int(event[f"{key}_source_col"]))
                or cell_lon != float(receipt["cell_lon"])
                or cell_lat != float(receipt["cell_lat"])
                or elevation != float(receipt["elevation_m"])
                or not isclose(offset, float(receipt["offset_m"]), rel_tol=1e-12, abs_tol=1e-8)
            ):
                raise ValueError(f"source registration mismatch: {eid}/{key}")
            path = fields / f"{eid}-{key}.npy"
            finite, cells = _field_counts(path, wet, r, c, receipt)
            start_r, start_c = r - r % SCALE_BLOCK, c - c % SCALE_BLOCK
            block = wet[start_r : start_r + SCALE_BLOCK, start_c : start_c + SCALE_BLOCK]
            rows.append(
                dict(
                    event_id=eid,
                    origin_utc=event["origin_utc"],
                    longitude=x,
                    latitude=y,
                    grid=key,
                    grid_version=version,
                    resolution_arcmin=arcmin,
                    grid_path=relief_path.as_posix(),
                    grid_sha256=relief_hash,
                    axes_path=axes.name,
                    axes_sha256=axis_hash,
                    seconds_path=path.name,
                    seconds_sha256=receipt["seconds_sha256"],
                    seconds_dtype="float64",
                    seconds_units="s since event origin",
                    crs="geographic lon/lat; WGS84 assumed for display",
                    axis_order="row: latitude south to north; column: longitude west to east",
                    registration="pixel centers",
                    vertical_reference="unknown",
                    relief_convention="signed m; finite negative wet; zero and positive dry",
                    source_row=r,
                    source_col=c,
                    cell_lon=cell_lon,
                    cell_lat=cell_lat,
                    offset_m=offset,
                    elevation_m=elevation,
                    source_wet=True,
                    etopo_aligned_block_wet_cells=int(block.sum()) if key == "etopo" else "NA",
                    etopo_aligned_block_source_central=(
                        r % SCALE_BLOCK == c % SCALE_BLOCK == 1 if key == "etopo" else "NA"
                    ),
                    cells=cells,
                    finite=finite,
                    wet_cells=wet_count,
                    nodata_cells=nodata_count,
                    dry_cells=cells - wet_count - nodata_count,
                    wet_without_finite_seconds=wet_count - finite,
                    probe_count=area.size,
                    probe_contract="1-degree strata; lon/lat centers offset +0.55 degrees",
                    probe_sha256=probes_sha,
                    field_receipts_sha256=FIELD_RECEIPTS_SHA256,
                    native_inventory_sha256=INVENTORY,
                    models_sha256=MODELS,
                    rejection_reason="none",
                )
            )
    return rows


def main() -> None:
    """Audit read-only inputs, then write a receipt into a fresh directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grid-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("output directory must be new")
    try:
        rows = audit(args.grid_root, FIELDS)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        free_bytes = disk_usage(args.out.parent).free
        if free_bytes < MIN_INVENTORY_FREE_BYTES:
            raise ValueError(f"Insufficient free space for inventory: {free_bytes:,} bytes")
        args.out.mkdir()
        write_table(args.out / "inventory.csv", rows)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Grid pair audit rejected: {exc}\n")
    print(f"Wrote {len(rows)} native field receipts; output filesystem free bytes: {free_bytes:,}")


if __name__ == "__main__":
    main()
