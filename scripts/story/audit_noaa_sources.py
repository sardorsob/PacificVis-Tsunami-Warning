"""Compare catalog origin provenance and containing grid pixels for two NOAA controls."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from analysis.story.bathymetry import (  # noqa: E402
    GEBCO_ROOT,
    REFINEMENT_HASH,
    BathymetryGrid,
    haversine_m,
    load_bathymetry,
)
from analysis.story.historical_relief import (  # noqa: E402
    ETOPO_PATH,
    ETOPO_SHA256,
    load_etopo,
)
from scripts.story.audit_contour_distance_spread import EVENTS  # noqa: E402
from scripts.story.benchmark_bathymetry import (  # noqa: E402
    Control,
    Row,
    containing_pixels,
    load_controls,
)

EVENT_DIR = Path("data/raw/arrival-recovery/ncei-event-metadata-v1")
CONTOUR_DIR = Path("data/raw/ncei/contours-v1")
USGS_DIR = Path("data/raw/usgs/screen-v1")
APP_SHA = "1ec0d8ad3e4f570c87a6c681ae067ecc57ca16ca15e22cdd911df95a81985986"
NOAA_SERVICE = "https://www.ngdc.noaa.gov/hazel/hazard-service/api/v1/tsunamis/events"
LAYER_SERVICE = "https://gis.ngdc.noaa.gov/arcgis/rest/services/ttt_contours/MapServer"


@dataclass(frozen=True)
class SourceSpec:
    ncei_id: int
    event_path: Path
    event_sha256: str
    event_date: date
    event_name: str
    event_country: str
    layer_id: int
    layer_title: str
    layer_sha256: str
    raw_title: str
    usgs_title: str
    usgs_sha256: str


SOURCES = {
    "usp000h1ys": SourceSpec(
        4440,
        EVENT_DIR / "recovery-ncei-events-941972806a3ab521.json",
        "4b70352adda23a7a126ee0e53c8f0ad9d8d98162719d3e7797d0b10402a64c98",
        date(2009, 9, 29),
        "SAMOA ISLANDS",
        "SAMOA",
        14,
        "2009/9/29 Samoa",
        "782568973dfc365831bf418f7aa9a470e251fa63c676c5c64823af55237373e2",
        "2009 Samoa",
        "M 8.1 - 2009 Samoa Earthquake",
        "9f738ae31abdee8ed51741e6cf4c6ebaa24d864538b94d16335ae20ddfe52247",
    ),
    "usc000f1s0": SourceSpec(
        5476,
        EVENT_DIR / "recovery-ncei-events-9cc92ad580e8051a.json",
        "9eb26242919ff0bba7b0b1bcf5a7bf4f543573984b6eb4e95902edda6b504f91",
        date(2013, 2, 6),
        "SANTA CRUZ ISLANDS",
        "SOLOMON ISLANDS",
        18,
        "2013/2/6 Solomon Islands",
        "a0af8cc915702a691bb65ef868c05ac091164431030d8c4ad591ba1f8fea59d5",
        "2013 Solomon Islands",
        "M 8.0 - 2013 Santa Cruz Islands Earthquake",
        "f4a3bb7d976ce725ace1bc521b5826aa51bf287f6c206133480926997c3698d0",
    ),
}


def checked_bytes(path: Path, expected: str) -> bytes:
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch: {path}")
    return raw


def event_origin(source_root: Path, event_id: str) -> tuple[float, float, datetime]:
    spec = SOURCES[event_id]
    archive: dict[str, Any] = json.loads(
        checked_bytes(source_root / spec.event_path, spec.event_sha256)
    )
    if archive["totalItems"] != 1 or len(archive["items"]) != 1:
        raise ValueError(f"Expected a unique NOAA event record: {event_id}")
    event = archive["items"][0]
    day = date(event["year"], event["month"], event["day"])
    if (event["id"], day, event["locationName"], event["country"]) != (
        spec.ncei_id,
        spec.event_date,
        spec.event_name,
        spec.event_country,
    ):
        raise ValueError(f"Unexpected NOAA event identity: {event_id}")
    if not 0 <= event["second"] < 60:
        raise ValueError(f"Unexpected NOAA origin seconds: {event_id}")
    timestamp = datetime(
        day.year, day.month, day.day, event["hour"], event["minute"], tzinfo=UTC
    ) + timedelta(seconds=event["second"])
    lon, lat = float(event["longitude"]), float(event["latitude"])
    if not (abs(lon) <= 180 and abs(lat) <= 90):
        raise ValueError(f"Invalid NOAA origin coordinates: {event_id}")
    return lon, lat, timestamp


def ncei_coordinates(source_root: Path, event_id: str) -> tuple[float, float]:
    """Pinned NOAA catalog coordinates, not a claim about model source parameters."""
    lon, lat, _ = event_origin(source_root, event_id)
    return lon, lat


def compare_metadata(source_root: Path, control: Control) -> Row:
    event_id = control.event_id
    spec = SOURCES[event_id]
    lon, lat, noaa_time = event_origin(source_root, event_id)
    layer_file = CONTOUR_DIR / f"{event_id}.metadata.json"
    layer: dict[str, Any] = json.loads(checked_bytes(source_root / layer_file, spec.layer_sha256))
    wkt = layer["sourceSpatialReference"]["wkt2"]
    if (
        (layer["id"], layer["name"], layer["geometryType"])
        != (spec.layer_id, spec.layer_title, "esriGeometryPolyline")
        or (int(control.metadata["layer_id"] or 0), control.metadata["layer_name"])
        != (spec.layer_id, spec.layer_title)
        or layer["spatialReference"]["wkid"] != 4326
        or layer["extent"]["spatialReference"]["wkid"] != 4326
        or not all(part in wkt for part in ('DATUM["WGS84"', "east,ORDER[1]", "north,ORDER[2]"))
    ):
        raise ValueError(f"Unexpected contour layer identity or CRS: {event_id}")
    fields = {str(f["name"]): str(f["type"]) for f in layer["fields"]}
    raw_path = Path(str(control.metadata["raw_path"]))
    original: dict[str, Any] = json.loads(
        checked_bytes(source_root / raw_path, str(control.metadata["raw_sha256"]))
    )
    properties = [f["properties"] for f in original["features"]]
    if (
        fields.get("HOURS") != "esriFieldTypeDouble"
        or fields.get("Name") != "esriFieldTypeString"
        or not properties
        or any(
            p["Name"] != spec.raw_title
            or type(p["HOURS"]) not in (int, float)
            or not np.isfinite(p["HOURS"])
            or set(p) != fields.keys() - {"Shape"}
            for p in properties
        )
    ):
        raise ValueError(f"Unexpected raw layer attributes: {event_id}")
    usgs_path = USGS_DIR / f"{event_id}.geojson"
    usgs: dict[str, Any] = json.loads(checked_bytes(source_root / usgs_path, spec.usgs_sha256))
    usgs_time = datetime(1970, 1, 1, tzinfo=UTC) + timedelta(
        milliseconds=usgs["properties"]["time"]
    )
    if (
        (usgs["id"], usgs["geometry"]["type"], usgs["properties"]["title"])
        != (event_id, "Point", spec.usgs_title)
        or tuple(usgs["geometry"]["coordinates"][:2]) != (control.source_lon, control.source_lat)
        or usgs_time != datetime.fromisoformat(str(control.metadata["origin_utc"]))
        or usgs_time.date() != spec.event_date
    ):
        raise ValueError(f"USGS cache disagrees with app origin/event identity: {event_id}")
    day = spec.event_date
    return dict(
        event_id=event_id,
        ncei_event_id=spec.ncei_id,
        ncei_location=spec.event_name,
        ncei_lon_deg=lon,
        ncei_lat_deg=lat,
        ncei_origin_utc=noaa_time.isoformat(),
        usgs_lon_deg=control.source_lon,
        usgs_lat_deg=control.source_lat,
        usgs_origin_utc=usgs_time.isoformat(),
        ncei_minus_usgs_utc_s=(noaa_time - usgs_time).total_seconds(),
        ncei_usgs_separation_km=float(haversine_m(lon, lat, control.source_lon, control.source_lat))
        / 1000,
        ncei_event_path=str(spec.event_path),
        ncei_event_sha256=spec.event_sha256,
        ncei_event_source_url=(
            f"{NOAA_SERVICE}?year={day.year}&month={day.month}&day={day.day}"
            "&op=and&itemsPerPage=20&page=1"
        ),
        usgs_cache_path=str(usgs_path),
        usgs_cache_sha256=spec.usgs_sha256,
        usgs_source_url=str(usgs["properties"]["url"]),
        usgs_title=spec.usgs_title,
        app_events_path=str(EVENTS),
        app_events_sha256=APP_SHA,
        layer_id=spec.layer_id,
        layer_title=spec.layer_title,
        layer_metadata_path=str(layer_file),
        layer_metadata_sha256=spec.layer_sha256,
        layer_source_url=f"{LAYER_SERVICE}/{spec.layer_id}",
        layer_horizontal_crs="WGS84; service EPSG:4326; native WKT lon/lat degrees",
        layer_hour_field="HOURS (double)",
        layer_raw_name=spec.raw_title,
        layer_raw_path=str(raw_path),
        layer_raw_sha256=control.metadata["raw_sha256"],
        layer_query_url=control.metadata["source_url"],
        limitation="Catalog coordinates and times; not documented NOAA model source parameters.",
    )


def cell_metadata(grid: BathymetryGrid, lon: float, lat: float, label: str) -> Row:
    ys, xs = containing_pixels(grid, np.array([lon]), np.array([lat]))
    row, col = int(ys[0]), int(xs[0])
    x, y, elevation = float(grid.lon[col]), float(grid.lat[row]), float(grid.elevation_m[row, col])
    return {
        f"{label}_row": row,
        f"{label}_col": col,
        f"{label}_cell_lon_deg": x,
        f"{label}_cell_lat_deg": y,
        f"{label}_cell_elevation_m": elevation if np.isfinite(elevation) else None,
        f"{label}_cell_depth_m": -elevation if np.isfinite(elevation) and elevation < 0 else None,
        f"{label}_cell_state": "nodata"
        if not np.isfinite(elevation)
        else "wet"
        if elevation < 0
        else "dry",
        f"{label}_cell_offset_km": float(haversine_m(lon, lat, x, y)) / 1000,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True, help="Primary archive checkout")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    checked_bytes(ROOT / EVENTS, APP_SHA)
    controls = [
        control
        for control in load_controls(args.source_root, ROOT / EVENTS, "evaluation")
        if control.event_id in SOURCES
    ]
    if {c.event_id for c in controls} != SOURCES.keys():
        raise ValueError("Expected both source-audit controls")
    grids = (
        (6, load_bathymetry(ROOT, 6), GEBCO_ROOT / "earth_gebco_06m_p.grd", REFINEMENT_HASH),
        (2, load_etopo(ROOT), ETOPO_PATH, ETOPO_SHA256),
    )
    rows: list[Row] = []
    for control in controls:
        base = compare_metadata(args.source_root, control)
        noaa_lon, noaa_lat = ncei_coordinates(args.source_root, control.event_id)
        for resolution, grid, grid_path, grid_sha in grids:
            rows.append(
                dict(
                    **base,
                    resolution_arcmin=resolution,
                    grid_path=str(grid_path),
                    grid_sha256=grid_sha,
                    **cell_metadata(grid, noaa_lon, noaa_lat, "ncei"),
                    **cell_metadata(grid, control.source_lon, control.source_lat, "usgs"),
                )
            )
    with args.output.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
