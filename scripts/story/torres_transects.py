"""Sample native NOAA contour intersections and global FMM at fixed Torres transects."""

from __future__ import annotations

import argparse
import csv
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from hashlib import sha256
from itertools import pairwise
from math import floor, isfinite
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from analysis.story.bathymetry import (  # noqa: E402
    GEBCO_ROOT,
    REFINEMENT_HASH,
    BathymetryGrid,
    FloatArray,
    load_bathymetry,
)
from analysis.story.fast_marching import solve  # noqa: E402
from analysis.story.historical_relief import ETOPO_PATH, ETOPO_SHA256, load_etopo  # noqa: E402
from scripts.story.audit_contour_distance_spread import (  # noqa: E402
    EVENTS,
    LON_LIMIT,
    checked_geojson,
)
from scripts.story.benchmark_bathymetry import HOURS, Control, Row, load_controls  # noqa: E402

TARGETS = {"usp000h1ys", "usc000f1s0"}
LATITUDES = (-10.25, -10.0, -11.0)
WEST = 140.0
EAST = 144.0
type Pixel = tuple[int, int]


@dataclass(frozen=True)
class Crossing:
    longitude: float
    part: int
    segment: int
    position: float


def feature_crossings(
    parts: Sequence[Sequence[Sequence[float]]], transect_lat: float
) -> list[Crossing]:
    """Intersect native linear lon/lat segments; de-duplicate exact vertex hits per feature."""
    result: list[Crossing] = []
    vertices: set[float] = set()
    for part_index, part in enumerate(parts):
        if len(part) < 2 or any(
            len(p) != 2 or not (abs(p[0]) <= LON_LIMIT and abs(p[1]) <= 90) for p in part
        ):
            raise ValueError("Invalid native contour coordinates")
        for segment_index, ((x1, y1), (x2, y2)) in enumerate(pairwise(part)):
            if abs(x2 - x1) > 180:
                # An apparent chord through the interior may actually cross the dateline.
                continue
            if not min(y1, y2) <= transect_lat <= max(y1, y2):
                continue
            if y1 == y2:
                lower = max(WEST, min(x1, x2))
                upper = min(EAST, max(x1, x2))
                if lower < upper:
                    raise ValueError(
                        f"Native collinear overlap: lat={transect_lat}, part={part_index}, "
                        f"segment={segment_index}, overlap=[{lower}, {upper}]"
                    )
                if lower > upper:
                    continue
                longitude = lower
                position = 0.0 if longitude == x1 else 1.0
            elif y1 == transect_lat:
                position, longitude = 0.0, x1
            elif y2 == transect_lat:
                position, longitude = 1.0, x2
            else:
                position = (transect_lat - y1) / (y2 - y1)
                longitude = x1 + position * (x2 - x1)
            if not WEST <= longitude <= EAST:
                continue
            if position in (0.0, 1.0):
                if longitude in vertices:
                    continue
                vertices.add(longitude)
            result.append(Crossing(float(longitude), part_index, segment_index, position))
    return result


def transect_pixels(grid: BathymetryGrid, lon: float, lat: float) -> tuple[list[Pixel], bool, bool]:
    """Select a containing pixel with ties north/east and optionally its southern neighbor."""

    def index(axis: FloatArray, coordinate: float) -> tuple[int, bool]:
        step = float((axis[-1] - axis[0]) / (len(axis) - 1))
        pos = (coordinate - (float(axis[0]) - step / 2)) / step
        nearest = round(pos)
        edge = abs(pos - nearest) <= 1e-9
        cell = nearest if edge else floor(pos)
        if not 0 <= cell < len(axis):
            raise ValueError("Coordinate outside grid")
        return cell, edge

    row, edge_latitude = index(grid.lat, lat)
    col, edge_longitude = index(grid.lon, lon)
    cells = [(row, col)]
    if row > 0 and edge_latitude:
        cells.append((row - 1, col))
    return cells, edge_latitude, edge_longitude


def crossing_rows(collection: dict[str, Any], control: Control) -> list[Row]:
    """Provide at least one row per transect and hour, including absent/no-hit hours."""
    features: dict[int, list[dict[str, Any]]] = {h: [] for h in HOURS}
    object_ids: set[int] = set()
    for feature in collection["features"]:
        p = feature["properties"]
        identifier = p["OBJECTID"]
        if type(identifier) is not int or identifier in object_ids:
            raise ValueError(f"Invalid or duplicate OBJECTID: {control.event_id} {identifier}")
        object_ids.add(identifier)
        hour = p["HOURS"]
        if type(hour) not in (int, float) or not isfinite(hour):
            raise ValueError(f"Invalid contour HOURS: {control.event_id} {hour}")
        if hour in features:
            features[int(hour)].append(feature)
    rows: list[Row] = []
    for lat in LATITUDES:
        for hour, native_features in features.items():
            hits: list[tuple[int, Crossing]] = []
            for feature in native_features:
                identifier = feature["properties"]["OBJECTID"]
                geometry = feature["geometry"]
                coordinates = geometry["coordinates"]
                if geometry["type"] == "LineString":
                    coordinates = [coordinates]
                elif geometry["type"] != "MultiLineString":
                    raise ValueError(f"Invalid native geometry: {control.event_id} {identifier}")
                try:
                    hits.extend((identifier, hit) for hit in feature_crossings(coordinates, lat))
                except ValueError as exc:
                    raise ValueError(
                        f"{control.event_id}, hour {hour}, OBJECTID {identifier}: {exc}"
                    ) from exc
            base: Row = dict(
                event_id=control.event_id,
                method="global_fmm_usgs_app",
                transect_lat_deg=lat,
                transect_west_deg=WEST,
                transect_east_deg=EAST,
                contour_label_hours=hour,
                ncei_raw_path=control.metadata["raw_path"],
                ncei_raw_sha256=control.metadata["raw_sha256"],
                ncei_source_url=control.metadata["source_url"],
                app_source_lon_deg=control.source_lon,
                app_source_lat_deg=control.source_lat,
                app_source_origin_utc=control.metadata["origin_utc"],
            )
            if not hits:
                rows.append(
                    dict(
                        **base,
                        crossing_state="no_hit" if native_features else "no_native_hour",
                        object_id=None,
                        part_index_0=None,
                        segment_index_0=None,
                        segment_position=None,
                        crossing_lon_deg=None,
                    )
                )
            for identifier, hit in hits:
                rows.append(
                    dict(
                        **base,
                        crossing_state="native_hit",
                        object_id=identifier,
                        part_index_0=hit.part,
                        segment_index_0=hit.segment,
                        segment_position=hit.position,
                        crossing_lon_deg=hit.longitude,
                    )
                )
    return rows


def model_samples(row: Row, grid: BathymetryGrid, travel: FloatArray | None) -> list[Row]:
    empty: Row = dict(
        pixel_choice=None,
        latitude_edge=None,
        longitude_edge=None,
        pixel_row=None,
        pixel_col=None,
        pixel_lon_deg=None,
        pixel_lat_deg=None,
        pixel_elevation_m=None,
        pixel_depth_m=None,
        model_hours=None,
        model_minus_label_min=None,
    )
    lon = row["crossing_lon_deg"]
    if lon is None:
        return [dict(**empty, sample_state=str(row["crossing_state"]))]
    lat, hour = row["transect_lat_deg"], row["contour_label_hours"]
    if not isinstance(lon, float) or not isinstance(lat, float) or not isinstance(hour, int):
        raise ValueError("Malformed crossing row")
    cells, lat_edge, lon_edge = transect_pixels(grid, lon, lat)
    samples: list[Row] = []
    for i, (r, c) in enumerate(cells):
        z = float(grid.elevation_m[r, c])
        seconds = float(travel[r, c]) if travel is not None else float("inf")
        state = (
            "nodata"
            if not isfinite(z)
            else "dry"
            if z >= 0
            else "dry_or_nodata_source"
            if travel is None
            else "unreachable"
            if not isfinite(seconds)
            else "finite"
        )
        samples.append(
            dict(
                pixel_choice="primary_north_east" if i == 0 else "adjacent_south",
                latitude_edge=lat_edge,
                longitude_edge=lon_edge,
                pixel_row=r,
                pixel_col=c,
                pixel_lon_deg=float(grid.lon[c]),
                pixel_lat_deg=float(grid.lat[r]),
                pixel_elevation_m=z if isfinite(z) else None,
                pixel_depth_m=-z if isfinite(z) and z < 0 else None,
                model_hours=seconds / 3600 if state == "finite" else None,
                model_minus_label_min=seconds / 60 - hour * 60 if state == "finite" else None,
                sample_state=state,
            )
        )
    return samples


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True, help="Primary archive checkout")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    events_path = ROOT / EVENTS
    events_digest = sha256(events_path.read_bytes()).hexdigest()
    controls = [
        c
        for c in load_controls(args.source_root, events_path, "evaluation")
        if c.event_id in TARGETS
    ]
    if {c.event_id for c in controls} != TARGETS:
        raise ValueError("Expected the two exact transect controls")
    # Verify/construct all intersections before any expensive solver work.
    contours = {
        c.event_id: crossing_rows(
            checked_geojson(
                args.source_root, Path(str(c.metadata["raw_path"])), str(c.metadata["raw_sha256"])
            ),
            c,
        )
        for c in controls
    }
    rows: list[Row] = []
    for resolution in (6, 2):
        if resolution == 6:
            grid = load_bathymetry(ROOT, 6)
            grid_name, digest = GEBCO_ROOT / "earth_gebco_06m_p.grd", REFINEMENT_HASH
        else:
            grid = load_etopo(ROOT)
            grid_name, digest = ETOPO_PATH, ETOPO_SHA256
        for control in controls:
            source_pixels, _, _ = transect_pixels(grid, control.source_lon, control.source_lat)
            r, c = source_pixels[0]
            z = float(grid.elevation_m[r, c])
            travel = solve(grid, r, c, "fmm", periodic=True) if isfinite(z) and z < 0 else None
            for crossing in contours[control.event_id]:
                for sample in model_samples(crossing, grid, travel):
                    rows.append(
                        dict(
                            **crossing,
                            resolution_arcmin=resolution,
                            grid_path=str(grid_name),
                            grid_sha256=digest,
                            app_source_path=str(EVENTS),
                            app_source_sha256=events_digest,
                            app_source_row=r,
                            app_source_col=c,
                            app_source_cell_elevation_m=z if isfinite(z) else None,
                            **sample,
                        )
                    )
            del travel
        del grid
    with args.output.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
