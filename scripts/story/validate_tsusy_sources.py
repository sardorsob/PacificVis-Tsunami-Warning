"""Audit the 33 pinned native IH-Tsusy grids without inferring units or physical time zero."""

import argparse
import csv
import io
import json
import math
from collections.abc import Mapping
from datetime import datetime, timedelta
from pathlib import Path
from typing import cast

import h5py  # pyright: ignore[reportMissingTypeStubs]
import numpy as np
from numpy.typing import ArrayLike

from scripts.story.screen_pacific_observations import COMPOUND_EVENTS, checked_bytes
from scripts.story.screen_tsusy import (
    CATALOG,
    GRID_SHAPE,
    MADRID,
    RAW,
    ROOT,
    STEP,
    STORY,
    FloatArray,
    catalog_row,
    inspect_grid,
)

MANIFEST = "artifacts/eda/story/animation-recovery-v1/native-grids.csv"
MANIFEST_SHA = "f2cda572d3a7faa475b53ca61be90997f3ad381d57bca57b70e84d63b45e5ce3"
EVENTS = "app/demo-public/data/events.json"
EVENTS_SHA = "1ec0d8ad3e4f570c87a6c681ae067ecc57ca16ca15e22cdd911df95a81985986"
EARTH_RADIUS_KM = 6371.0
REMOTE_KM = 500
FINITE_FAULT = ("focalId", "depth", "faultLength", "faultWidth", "slip", "dip", "strike", "rake")
MOMENT_TENSOR = ("mpp", "mrp", "mrr", "mrt", "mtp", "mtt")
AITAPE = "usp0008rpa"

type Row = dict[str, str | int | float]


def grid_diagnostics(
    values: FloatArray, longitude: ArrayLike, latitude: ArrayLike, lon0: float, lat0: float
) -> Row:
    """Measure cell support and spherical distances; indices are zero-based native x/y."""
    x, y = np.asarray(longitude, dtype=np.float64), np.asarray(latitude, dtype=np.float64)
    if x.ndim != 1 or y.ndim != 1 or values.shape != (x.size, y.size):
        raise ValueError("expected longitude-first cell array")
    if not (x.size and y.size and np.isfinite(x).all() and np.isfinite(y).all()):
        raise ValueError("invalid coordinate axes")
    if not (math.isfinite(lon0) and math.isfinite(lat0) and abs(lat0) <= 90):
        raise ValueError("invalid event coordinates")
    lat = np.deg2rad(y)[None, :]
    phi = math.radians(lat0)
    lon_delta = np.deg2rad((x - lon0 + 180) % 360 - 180)[:, None]
    half_chord = np.sin((lat - phi) / 2) ** 2 + np.cos(lat) * math.cos(phi) * (
        np.sin(lon_delta / 2) ** 2
    )
    distance = 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(np.clip(half_chord, 0, 1)))
    finite = np.isfinite(values)
    zeros = values == 0
    positive = finite & (values > 0)
    negative = finite & (values < 0)

    # Eight neighbors, wrapping longitude but not crossing the latitude edges.
    padded = np.pad(finite, ((0, 0), (1, 1)), constant_values=False)
    neighbors = np.zeros_like(finite)
    for dx in (-1, 0, 1):
        shifted = np.roll(padded, dx, axis=0)
        for dy in (-1, 0, 1):
            if dx or dy:
                neighbors |= shifted[:, (1 + dy) : (1 + dy + y.size)]

    near_i, near_j = (int(i) for i in np.unravel_index(distance.argmin(), distance.shape))
    value = float(values[near_i, near_j])
    state = (
        "nan"
        if math.isnan(value)
        else "posinf"
        if value == math.inf
        else "neginf"
        if value == -math.inf
        else "negative"
        if value < 0
        else "zero"
        if value == 0
        else "positive"
    )
    valid = finite & ~negative
    remote = positive & (distance > REMOTE_KM)
    # Min/max leave a blank when no cell supports the requested diagnostic.
    row: Row = dict(
        nan_count=int(np.isnan(values).sum()),
        posinf_count=int(np.isposinf(values).sum()),
        neginf_count=int(np.isneginf(values).sum()),
        negative_count=int(negative.sum()),
        positive_count=int(positive.sum()),
        zero_count=int(zeros.sum()),
        isolated_zero_count=int((zeros & ~neighbors).sum()),
        nearest_cell_row=near_j,
        nearest_cell_col=near_i,
        nearest_cell_lon=float(x[near_i]),
        nearest_cell_lat=float(y[near_j]),
        nearest_cell_km=round(float(distance[near_i, near_j]), 6),
        nearest_cell_state=state,
        nearest_cell_value_raw=value if math.isfinite(value) else "",
        nearest_nonnegative_km=round(float(distance[valid].min()), 6) if valid.any() else "",
        nearest_zero_km="",
        farthest_zero_km="",
        farthest_zero_row="",
        farthest_zero_col="",
        farthest_zero_lon="",
        farthest_zero_lat="",
        remote_positive_min_raw=float(values[remote].min()) if remote.any() else "",
    )
    if zeros.any():
        ix, iy = np.nonzero(zeros)
        zero_distance = distance[ix, iy]
        k = int(zero_distance.argmax())
        row.update(
            nearest_zero_km=round(float(zero_distance.min()), 6),
            farthest_zero_km=round(float(zero_distance[k]), 6),
            farthest_zero_row=int(iy[k]),
            farthest_zero_col=int(ix[k]),
            farthest_zero_lon=float(x[ix[k]]),
            farthest_zero_lat=float(y[iy[k]]),
        )
    return row


def _number(record: Mapping[str, object], field: str) -> float:
    value = record.get(field)
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise ValueError(f"missing or invalid numeric {field}")
    return float(value)


def _source_record(receipt: Mapping[str, str], event: Mapping[str, object], raw: Path) -> Row:
    """Join the pinned event and exact Madrid catalog record to one verified native file."""
    eid = receipt["event_id"]
    origin = event["origin_time_utc"]
    if not isinstance(origin, str):
        raise ValueError(f"{eid}: invalid story origin")
    story_lon, story_lat, story_mag = (
        _number(event, k) for k in ("longitude", "latitude", "magnitude")
    )
    identity = dict(event_id=eid, origin_utc=origin)
    parsed = datetime.fromisoformat(origin)
    if parsed.utcoffset() != timedelta(0):
        raise ValueError(f"{eid}: story origin is not explicit UTC")
    madrid_origin = parsed.astimezone(MADRID)
    day = madrid_origin.date()
    if (
        receipt["catalog_file"] != f"{day}.json"
        or receipt["grid_file"] != f"{eid}.nc"
        or receipt["catalog_url"] != f"{CATALOG}date-ini={day}&date-end={day + timedelta(days=1)}"
        or receipt["display_allowed"] != "false"
    ):
        raise ValueError(f"{eid}: mismatched receipt metadata")
    catalog_bytes = checked_bytes(
        raw, receipt["catalog_file"], receipt["catalog_sha256"], int(receipt["catalog_size"])
    )
    catalog = cast(list[dict[str, object]], json.loads(catalog_bytes))
    state, url = catalog_row(identity, catalog)
    if state != "candidate" or url != receipt["grid_url"]:
        raise ValueError(f"{eid}: exact Madrid catalog match failed ({state})")
    record = next(r for r in catalog if r.get("usgsId") == eid)
    point = cast(dict[str, object], record["point"])
    catalog_lon, catalog_lat = (_number(point, axis) for axis in ("lon", "lat"))
    catalog_mag = _number(record, "magnitude")
    lon_match = story_lon == catalog_lon
    lat_match = story_lat == catalog_lat
    mag_match = story_mag == catalog_mag
    point_coords_match = record.get("pointCoords") == [catalog_lon, catalog_lat]
    meta_missing = [
        k
        for k in (*FINITE_FAULT, *MOMENT_TENSOR)
        if isinstance(record.get(k), bool)
        or not isinstance(record.get(k), int | float)
        or not math.isfinite(cast(float, record[k]))
    ]
    grid_bytes = checked_bytes(
        raw, receipt["grid_file"], receipt["grid_sha256"], int(receipt["size"])
    )
    grid = inspect_grid(grid_bytes)
    if any(
        str(grid[k]) != receipt[k]
        for k in ("finite_nonnegative", "max_value", "west", "units", "bracketed_levels")
    ):
        raise ValueError(f"{eid}: native grid disagrees with original screen")
    with h5py.File(io.BytesIO(grid_bytes), "r") as file:
        arrays: list[FloatArray] = []
        for key in ("TTT", "longitude", "latitude"):
            dataset = file[key]
            if not isinstance(dataset, h5py.Dataset):
                raise ValueError(f"{eid}: missing {key} dataset")
            arrays.append(np.asarray(cast(ArrayLike, dataset[:]), dtype=np.float64))
        values, lon, lat = arrays
    diagnostics = grid_diagnostics(values, lon, lat, story_lon, story_lat)
    count_keys = (
        "nan_count",
        "posinf_count",
        "neginf_count",
        "negative_count",
        "positive_count",
        "zero_count",
    )
    if sum(int(diagnostics[k]) for k in count_keys) != values.size:
        raise ValueError(f"{eid}: native cell accounting mismatch")

    caveats = ["grid units, arrival definition and time zero unverified; no historical validation"]
    disposition = "native_research_only"
    if not (lon_match and lat_match and mag_match and point_coords_match):
        caveats.append("catalog coordinates or magnitude disagree with pinned story metadata")
        disposition = "hold_metadata_mismatch"
    if eid in COMPOUND_EVENTS:
        caveats.append("multi-component event; modeled component attribution unresolved")
        disposition = "hold_compound_source"
    if eid == AITAPE:
        caveats.append("Aitape slump contribution not established by earthquake-source catalog")
        disposition = "hold_slump_source"
    if meta_missing:
        caveats.append("catalog source fields incomplete")
    if record.get("tsunamiGenerated") is not True:
        caveats.append("catalog tsunamiGenerated is not true; not physical evidence")
    if diagnostics["nearest_cell_state"] in {"nan", "posinf", "neginf", "negative"}:
        caveats.append("nearest epicenter cell lacks finite nonnegative support")
    if int(diagnostics["posinf_count"]) or int(diagnostics["neginf_count"]):
        caveats.append("grid has infinities in addition to declared NaN fill")
    if int(diagnostics["negative_count"]):
        caveats.append("grid has finite negative values")
    if diagnostics["farthest_zero_km"] != "" and float(diagnostics["farthest_zero_km"]) > REMOTE_KM:
        caveats.append("exact zero beyond 500 km; do not infer source or arrival meaning")

    return dict(
        event_id=eid,
        source_disposition=disposition,
        caveats="; ".join(caveats),
        native_manifest_sha256=MANIFEST_SHA,
        events_index_sha256=EVENTS_SHA,
        catalog_file=receipt["catalog_file"],
        catalog_size=int(receipt["catalog_size"]),
        catalog_sha256=receipt["catalog_sha256"],
        catalog_url=receipt["catalog_url"],
        grid_file=receipt["grid_file"],
        grid_size=int(receipt["size"]),
        grid_sha256=receipt["grid_sha256"],
        grid_url=url,
        catalog_usgs_id=str(record["usgsId"]),
        story_origin_utc=origin,
        story_origin_madrid=madrid_origin.isoformat(),
        catalog_origin_madrid_local=str(record["usgsDateTime"]),
        exact_catalog_id_and_madrid_clock="true",
        story_lon=story_lon,
        story_lat=story_lat,
        story_magnitude=story_mag,
        catalog_lon=catalog_lon,
        catalog_lat=catalog_lat,
        catalog_magnitude=catalog_mag,
        longitude_match=json.dumps(lon_match),
        latitude_match=json.dumps(lat_match),
        magnitude_match=json.dumps(mag_match),
        catalog_point_coords_match=json.dumps(point_coords_match),
        catalog_tsunami_generated=json.dumps(record.get("tsunamiGenerated")),
        catalog_tsusy_executed=json.dumps(record.get("tsusyExecuted")),
        catalog_tsusy_error=json.dumps(record.get("tsusyError"), ensure_ascii=False),
        catalog_finite_fault_fields_complete=json.dumps(not set(meta_missing) & set(FINITE_FAULT)),
        catalog_moment_tensor_fields_complete=json.dumps(
            not set(meta_missing) & set(MOMENT_TENSOR)
        ),
        catalog_source_missing_or_nonfinite=" ".join(meta_missing),
        **{f"catalog_{k}": json.dumps(record.get(k)) for k in (*FINITE_FAULT, *MOMENT_TENSOR)},
        registration="longitude_latitude_coordinates_8_arcmin",
        native_lon_count=GRID_SHAPE[0],
        native_lat_count=GRID_SHAPE[1],
        native_step_degrees=STEP,
        native_west_lon=float(lon[0]),
        native_east_lon=float(lon[-1]),
        native_south_lat=float(lat[0]),
        native_north_lat=float(lat[-1]),
        ttt_units_attribute=receipt["units"],
        ttt_declared_fill="NaN",
        **diagnostics,
    )


def audit(root: Path, raw: Path, output: Path) -> None:
    """Write the deterministic 33-row catalog and native grid audit, or reject changed inputs."""
    manifest = checked_bytes(root, MANIFEST, MANIFEST_SHA).decode("utf-8")
    index = checked_bytes(root, EVENTS, EVENTS_SHA)
    events = cast(list[dict[str, object]], json.loads(index)["events"])
    by_id = {str(event["event_id"]): event for event in events}
    receipts = list(csv.DictReader(io.StringIO(manifest)))
    native = [r for r in receipts if r["status"] == "native_research_only"]
    ids = {r["event_id"] for r in native}
    if (
        len(ids) != len(native)
        or len(native) != 33
        or len(events) != len(by_id)
        or ids - by_id.keys()
    ):
        raise ValueError("pinned native cohort mismatch")
    rows = [_source_record(receipt, by_id[receipt["event_id"]], raw) for receipt in native]
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    """Run the read-only native-input audit and write its CSV."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=RAW)
    parser.add_argument("--output", type=Path, default=STORY / "tsusy-validation-v1/sources.csv")
    args = parser.parse_args()
    audit(ROOT, args.raw, args.output)


if __name__ == "__main__":
    main()
