"""Compare offline first-arrival prototypes with native published contour models.

This is model concordance, not observed arrival, warning, or hazard validation.
The two debug controls and the six evaluation controls are kept separate.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from hashlib import sha256
from math import sqrt
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from analysis.story.bathymetry import (  # noqa: E402
    EARTH_RADIUS_M,
    GEBCO_ROOT,
    GRAVITY_M_S2,
    SOURCE_HASHES,
    BathymetryGrid,
    build_graph,
    haversine_m,
    load_bathymetry,
    travel_time_seconds,
)
from scripts.story.audit_contour_distance_spread import (  # noqa: E402
    EVENTS,
    GEOD,
    LON_LIMIT,
    NATIVE,
    RAW,
    checked_geojson,
)

MAX_SEGMENT_M = 5_000
CONSTANT_DEPTH_M = 4_000.0
HOURS = range(1, 31)
RESOLUTIONS = (10, 20)
CONTROL_GROUPS = {
    "debug": ("usp000exfn", "usp000f2ab"),
    "evaluation": (
        "usp000fjta",
        "usp000h1ys",
        "official20100227063411530_30",
        "official20110311054624120_30",
        "usc000f1s0",
        "us20003k7a",
    ),
}
GRAPH_METHODS = {"wet_4000m": CONSTANT_DEPTH_M, "bathymetry": None}
DIRECT = "great_circle_4000m"
type Row = dict[str, str | int | float | bool | None]
type Lines = list[list[list[float]]]
type Floats = NDArray[np.float64]
type Ints = NDArray[np.int64]


@dataclass(frozen=True)
class LineSamples:
    """Midpoints and corresponding lengths in native line order."""

    lon: NDArray[np.float64]
    lat: NDArray[np.float64]
    length_m: NDArray[np.float64]


def sample_lines(lines: Lines) -> LineSamples:
    """Split native segments into at most 5 km WGS84-geodesic subsegments."""
    parts: list[NDArray[np.float64]] = []
    for line in lines:
        points = np.asarray(line, dtype=float)
        if (
            points.ndim != 2
            or points.shape[1] != 2
            or len(points) < 2
            or not np.all(np.isfinite(points))
            or np.any(np.abs(points[:, 0]) > LON_LIMIT)
            or np.any(np.abs(points[:, 1]) > 90)
        ):
            raise ValueError("Invalid native lon/lat line")
        parts.append(np.column_stack((points[:-1], points[1:])))
    if not parts:
        return LineSamples(np.empty(0), np.empty(0), np.empty(0))
    x1, y1, x2, y2 = np.concatenate(parts).T
    azimuth, _, length = GEOD.inv(x1, y1, x2, y2)
    coincident = (y1 == y2) & (((x1 - x2) % 360 == 0) | (np.abs(y1) == 90))
    keep = ~coincident & (length > 0)
    count = np.ceil(length[keep] / MAX_SEGMENT_M).astype(np.int64)
    lengths = np.repeat(length[keep] / count, count)
    if not len(lengths):
        return LineSamples(np.empty(0), np.empty(0), np.empty(0))
    ordinal = np.arange(len(lengths)) - np.repeat(np.cumsum(count) - count, count)
    lon, lat, _ = GEOD.fwd(
        np.repeat(x1[keep], count),
        np.repeat(y1[keep], count),
        np.repeat(azimuth[keep], count),
        (ordinal + 0.5) * lengths,
    )
    return LineSamples(lon, lat, lengths)


def residual_stats(
    residual_min: NDArray[np.float64],
    length_m: NDArray[np.float64],
    support: NDArray[np.bool_],
) -> Row:
    """Report finite length-weighted errors and corresponding coverage."""
    valid = support & np.isfinite(residual_min)
    signed, weight = residual_min[valid], length_m[valid]
    row: Row = dict(
        sample_count_total=len(length_m),
        sample_count_valid=len(weight),
        length_km_total=float(length_m.sum() / 1000),
        length_km_valid=float(weight.sum() / 1000),
        signed_mean_min=None,
        mae_min=None,
        p90_absolute_min=None,
    )
    if len(weight):
        absolute = np.abs(signed)
        order = np.argsort(absolute)
        cdf = np.cumsum(weight[order])
        row.update(
            signed_mean_min=float(np.average(signed, weights=weight)),
            mae_min=float(np.average(absolute, weights=weight)),
            p90_absolute_min=float(absolute[order[np.searchsorted(cdf, 0.90 * cdf[-1])]]),
        )
    return row


@dataclass(frozen=True)
class Control:
    """Native samples and provenance for one selected, verified event."""

    event_id: str
    source_lon: float
    source_lat: float
    samples: LineSamples
    hour: Ints
    available_hours: frozenset[int]
    metadata: Row


def hour_lines(collection: dict[str, Any]) -> dict[float, Lines]:
    """Preserve all native line components, grouped by published hour."""
    by_hour: dict[float, Lines] = {}
    for feature in collection["features"]:
        hour = feature["properties"]["HOURS"]
        if type(hour) not in (int, float) or not np.isfinite(hour):
            raise ValueError("Invalid native contour HOURS value")
        geometry = feature["geometry"]
        if geometry["type"] == "LineString":
            lines = [geometry["coordinates"]]
        elif geometry["type"] == "MultiLineString":
            lines = geometry["coordinates"]
        else:
            raise ValueError("Expected native line geometry")
        by_hour.setdefault(hour, []).extend(lines)
    return by_hour


def load_controls(source_root: Path, events_path: Path, group: str) -> list[Control]:
    """Check exact IDs and paired hashes; read geometry only for this group."""
    events: list[dict[str, Any]] = json.loads(events_path.read_bytes())["events"]
    app_controls = [event for event in events if event["layers"] is not None]
    app_controls.sort(key=lambda event: (event["origin_time_utc"], event["event_id"]))
    ids = CONTROL_GROUPS["debug"] + CONTROL_GROUPS["evaluation"]
    manifest: list[dict[str, Any]] = json.loads(
        (source_root / NATIVE / "manifest.json").read_bytes()
    )
    by_id = {record["event_id"]: record for record in manifest}
    if tuple(event["event_id"] for event in app_controls) != ids or not (
        len(manifest) == len(ids) and by_id.keys() == set(ids)
    ):
        raise ValueError("Expected the eight exact chronological app/native controls")

    selected: list[Control] = []
    for event in app_controls:
        event_id = event["event_id"]
        if event_id not in CONTROL_GROUPS[group]:
            continue
        record = by_id[event_id]
        processed = NATIVE / f"{event_id}.geojson"
        raw = RAW / "contours-v1" / f"{event_id}.geojson.json"
        if event_id == "official20110311054624120_30":
            raw = RAW / "ttt_contours_2011_tohoku_layer17.geojson"
        if (
            record["units"],
            record["coordinate_order"],
            record["crs"],
            record["processed_path"],
            record["local_path"],
        ) != (
            "hours",
            "longitude, latitude",
            "EPSG:4326 requested from service",
            str(processed),
            str(raw),
        ):
            raise ValueError(f"Unexpected native contour metadata: {event_id}")
        native = hour_lines(checked_geojson(source_root, processed, record["processed_sha256"]))
        upstream = hour_lines(checked_geojson(source_root, raw, record["raw_sha256"]))
        if native != upstream:
            raise ValueError(f"Processed hour-line geometry differs from raw: {event_id}")
        blocks = [sample_lines(native.get(hour, [])) for hour in HOURS]
        lon, lat = float(event["longitude"]), float(event["latitude"])
        if not (abs(lon) <= 180 and abs(lat) <= 90):
            raise ValueError(f"Invalid app epicenter: {event_id}")
        selected.append(
            Control(
                event_id,
                lon,
                lat,
                LineSamples(
                    np.concatenate([block.lon for block in blocks]),
                    np.concatenate([block.lat for block in blocks]),
                    np.concatenate([block.length_m for block in blocks]),
                ),
                np.repeat(np.array(HOURS), [len(block.lon) for block in blocks]),
                frozenset(hour for hour in HOURS if hour in native),
                dict(
                    origin_utc=event["origin_time_utc"],
                    native_sha256=record["processed_sha256"],
                    raw_sha256=record["raw_sha256"],
                    native_path=str(processed),
                    raw_path=str(raw),
                    source_url=record["source_url"],
                    layer_id=record["layer_id"],
                    layer_name=record["layer_name"],
                ),
            )
        )
    return selected


def containing_pixels(grid: BathymetryGrid, lon: Floats, lat: Floats) -> tuple[Ints, Ints]:
    """Containing pixels on the pinned regular global grids, with longitude wrap."""
    dlon = 360 / len(grid.lon)
    dlat = float((grid.lat[-1] - grid.lat[0]) / (len(grid.lat) - 1))
    south = float(grid.lat[0]) - dlat / 2
    west = float(grid.lon[0]) - dlon / 2
    col = (((lon - west) % 360) / dlon).astype(np.int64) % len(grid.lon)
    row = np.clip(((lat - south) / dlat).astype(np.int64), 0, len(grid.lat) - 1)
    return row, col


def coastal_pixels(wet: NDArray[np.bool_], row: Ints, col: Ints) -> NDArray[np.bool_]:
    """Wet target pixel with at least one dry 8-neighbour; a scale-specific proxy."""
    dry_neighbor = np.zeros(len(row), dtype=bool)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if (dy, dx) != (0, 0):
                y, x = row + dy, (col + dx) % wet.shape[1]
                outside = (y < 0) | (y >= wet.shape[0])
                dry_neighbor |= ~outside & ~wet[np.clip(y, 0, wet.shape[0] - 1), x]
    return wet[row, col] & dry_neighbor


def source_setup(
    grid: BathymetryGrid,
    wet: NDArray[np.bool_],
    control: Control,
    resolution: int,
) -> tuple[Row, tuple[float, float] | None, tuple[float, float] | None]:
    """Record the app-to-pixel offset and admit only wet source pixels."""
    lon, lat = control.source_lon, control.source_lat
    rows, cols = containing_pixels(grid, np.array([lon]), np.array([lat]))
    row, col = int(rows[0]), int(cols[0])
    cell_lon, cell_lat = float(grid.lon[col]), float(grid.lat[row])
    central = (lon, lat) if wet[row, col] else None
    north = None
    north_status = "not_tested_at_resolution"
    if resolution == 10:
        if central is None:
            north_status = "central_dry_or_nodata"
        elif row + 1 == len(grid.lat):
            north_status = "outside_grid"
        elif not wet[row + 1, col]:
            north_status = "dry_or_nodata"
        else:
            north = (cell_lon, float(grid.lat[row + 1]))
            north_status = "wet"
    metadata: Row = dict(
        event_id=control.event_id,
        resolution_arcmin=resolution,
        epicenter_lon=lon,
        epicenter_lat=lat,
        central_row=row,
        central_col=col,
        central_lon=cell_lon,
        central_lat=cell_lat,
        central_offset_km=float(haversine_m(lon, lat, cell_lon, cell_lat).item() / 1000),
        central_status="wet" if central else "dry_or_nodata",
        north_status=north_status,
        north_lon=north[0] if north else None,
        north_lat=north[1] if north else None,
        **control.metadata,
    )
    return metadata, central, north


@dataclass
class Prediction:
    """Only line-sampled times, in minutes, are retained across graph builds."""

    central: dict[str, Floats]
    north: dict[str, Floats]
    coastal: NDArray[np.bool_]


def compare_controls(
    controls: list[Control],
    grid_root: Path,
) -> tuple[dict[str, Prediction], list[Row]]:
    """Solve each graph once per eligible source, one resident graph at a time."""
    predictions: dict[str, Prediction] = {}
    source_rows: list[Row] = []
    for control in controls:
        samples = control.samples
        direct = haversine_m(control.source_lon, control.source_lat, samples.lon, samples.lat)
        direct /= 60 * sqrt(GRAVITY_M_S2 * CONSTANT_DEPTH_M)
        predictions[control.event_id] = Prediction(
            {DIRECT: direct}, {}, np.zeros(len(direct), bool)
        )
    for resolution in RESOLUTIONS:
        grid = load_bathymetry(grid_root, resolution)
        wet = np.isfinite(grid.elevation_m) & (grid.elevation_m < 0)
        sources = [source_setup(grid, wet, control, resolution) for control in controls]
        source_rows.extend(metadata for metadata, _, _ in sources)
        targets = [containing_pixels(grid, c.samples.lon, c.samples.lat) for c in controls]
        if resolution == 10:
            for control, (row, col) in zip(controls, targets, strict=True):
                predictions[control.event_id].coastal = coastal_pixels(wet, row, col)

        for method, depth in GRAPH_METHODS.items():
            graph = build_graph(grid, constant_depth_m=depth)
            label = f"{method}_{resolution}arcmin"
            for control, (_, central, north), (row, col) in zip(
                controls,
                sources,
                targets,
                strict=True,
            ):
                prediction = predictions[control.event_id]
                for output, coordinates in (
                    (prediction.central, central),
                    (prediction.north, north),
                ):
                    if output is prediction.north and resolution != 10:
                        continue
                    if coordinates is None or not len(row):
                        output[label] = np.full(len(row), np.inf)
                    else:
                        times = travel_time_seconds(grid, graph, *coordinates)
                        output[label] = times[row, col] / 60
                        del times
            del graph
    return predictions, source_rows


def summarize(control: Control, prediction: Prediction) -> tuple[list[Row], list[Row]]:
    """Summarize all requested hours and a length-pooled result within each event."""
    hours = control.hour
    weight = control.samples.length_m
    common = np.logical_and.reduce([np.isfinite(value) for value in prediction.central.values()])
    series: list[tuple[str, str, Floats, NDArray[np.bool_], NDArray[np.bool_]]] = []
    all_samples = np.ones(len(weight), bool)
    reference = 60 * hours
    for method, value in prediction.central.items():
        residual = value - reference
        series.extend(
            [
                (method, "individual", residual, all_samples, all_samples),
                (method, "common", residual, common, all_samples),
                (method, "common_coastal_10arcmin", residual, common, prediction.coastal),
            ]
        )
    if prediction.north:
        paired = common & np.logical_and.reduce(
            [np.isfinite(value) for value in prediction.north.values()]
        )
        for method, north in prediction.north.items():
            central = prediction.central[method]
            delta: Floats = np.full(len(weight), np.nan)
            np.subtract(north, central, out=delta, where=paired)
            series.extend(
                [
                    (method, "north_pair_central", central - reference, paired, all_samples),
                    (method, "north_pair_shifted", north - reference, paired, all_samples),
                    (method, "north_pair_shifted_minus_central", delta, paired, all_samples),
                ]
            )

    hourly: list[Row] = []
    event: list[Row] = []
    for hour in (*HOURS, None):
        in_hour = all_samples if hour is None else hours == hour
        for method, support, residual, included, denominator in series:
            sample_set = in_hour & denominator
            stats = residual_stats(residual[sample_set], weight[sample_set], included[sample_set])
            if hour is not None and hour not in control.available_hours:
                status = "missing_hour"
            elif not np.any(in_hour):
                status = "zero_length_geometry"
            elif not stats["sample_count_total"]:
                status = "no_samples_in_slice"
            elif not stats["sample_count_valid"]:
                status = "no_finite_support"
            else:
                status = "finite_support"
            row: Row = dict(
                event_id=control.event_id,
                method=method,
                support=support,
                coverage_status=status,
                **stats,
            )
            if hour is None:
                event.append(dict(hours_with_geometry=len(control.available_hours), **row))
            else:
                hourly.append(dict(hour=hour, **row))
    return hourly, event


def write_table(path: Path, rows: list[Row]) -> None:
    """Export explicit NA for undefined statistics, preserving zero coverage."""
    with path.open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows({k: "NA" if v is None else v for k, v in row.items()} for row in rows)


def run_benchmark(source_root: Path, grid_root: Path, output_dir: Path, group: str) -> None:
    """Run exactly one group and refuse to overwrite a prior result bundle."""
    if output_dir.exists() and (not output_dir.is_dir() or any(output_dir.iterdir())):
        raise ValueError(f"Output must be a new or empty directory: {output_dir}")
    events_path = grid_root / EVENTS
    controls = load_controls(source_root, events_path, group)
    predictions, sources = compare_controls(controls, grid_root)
    hourly: list[Row] = []
    summaries: list[Row] = []
    for control in controls:
        event_hourly, summary = summarize(control, predictions[control.event_id])
        hourly.extend(event_hourly)
        summaries.extend(summary)
    output_dir.mkdir(parents=True, exist_ok=True)
    outputs = {
        "event-hour.csv": hourly,
        "event-summary.csv": summaries,
        "sources.csv": sources,
    }
    for name, rows in outputs.items():
        write_table(output_dir / name, rows)
    manifest = dict(
        comparison="published NOAA model concordance; not observational or operational validation",
        group=group,
        split=CONTROL_GROUPS,
        hours=list(HOURS),
        max_geodesic_subsegment_m=MAX_SEGMENT_M,
        sampling="WGS84 geodesic approximation; native datum unverified; midpoint pixel lookup",
        constant_depth_m=CONSTANT_DEPTH_M,
        gravity_m_s2=GRAVITY_M_S2,
        sphere_radius_m=EARTH_RADIUS_M,
        coastal_proxy="10 arcmin wet target with at least one non-wet eight-neighbour pixel",
        source_pair="one 10 arcmin cell north; all central and both shifted methods must be finite",
        comparison_support="intersection of finite values for all five central methods",
        metrics="length-weighted; model minus published except shifted minus central delta",
        p90="inverted weighted empirical CDF of absolute residuals",
        events_sha256=sha256(events_path.read_bytes()).hexdigest(),
        native_manifest_sha256=sha256(
            (source_root / NATIVE / "manifest.json").read_bytes()
        ).hexdigest(),
        grids=[
            dict(
                resolution_arcmin=r, path=str(GEBCO_ROOT / f"earth_gebco_{r}m_p.grd"), sha256=digest
            )
            for r, digest in SOURCE_HASHES.items()
        ],
        outputs={
            name: dict(rows=len(rows), sha256=sha256((output_dir / name).read_bytes()).hexdigest())
            for name, rows in outputs.items()
        },
    )
    with (output_dir / "manifest.json").open("x", encoding="utf-8") as file:
        json.dump(manifest, file, indent=2)
        file.write("\n")


def main() -> None:
    """Run the frozen debug or evaluation split against explicit local input paths."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--group", choices=CONTROL_GROUPS, required=True)
    args = parser.parse_args()
    run_benchmark(args.source_root, ROOT, args.output_dir, args.group)
    print(f"Wrote {args.group} contour concordance results → {args.output_dir}")


if __name__ == "__main__":
    main()
