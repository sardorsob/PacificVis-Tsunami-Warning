"""Describe source-distance spread along native published hour-5 lines, offline.

WGS84 geodesics approximate distances on the archived lon/lat coordinates; their
source datum is unverified. This diagnostic is not a travel-time comparison.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from bisect import bisect_left
from hashlib import sha256
from itertools import accumulate, pairwise
from math import isfinite
from pathlib import Path
from typing import Any

from pyproj import Geod

ROOT = Path(__file__).resolve().parents[2]
EVENTS = Path("app/demo-public/data/events.json")
NATIVE = Path("data/processed/arrival-contours/foundation-v2")
RAW = Path("data/raw/ncei")
GEOD = Geod(ellps="WGS84")
HOUR = 5
CONTROL_COUNT = 8
QUANTILES = (0.1, 0.5, 0.9)
# Preserve the service's sub-nanodegree precision excursions at the dateline.
LON_LIMIT = 180.0 + 1e-8


def distance_spread(
    lon: float,
    lat: float,
    lines: list[list[list[float]]],
) -> tuple[float, float, float, int]:
    """Return empirical p10/p50/p90 km and nonzero segment count.

    Each segment contributes its geodesic midpoint's distance from the app
    epicenter, weighted by its geodesic length. A quantile is the first distance
    whose cumulative weight reaches the corresponding fraction of total length.
    """
    if not (abs(lon) <= 180.0 and abs(lat) <= 90.0):
        raise ValueError("Invalid app source coordinate")
    weighted: list[tuple[float, float]] = []
    for line in lines:
        if len(line) < 2 or any(
            len(point) != 2 or not (abs(point[0]) <= LON_LIMIT and abs(point[1]) <= 90.0)
            for point in line
        ):
            raise ValueError("Invalid native lon/lat line")
        for (x1, y1), (x2, y2) in pairwise(line):
            # Some coincident endpoints produce a tiny nonzero numerical distance.
            if y1 == y2 and ((x1 - x2) % 360 == 0 or abs(y1) == 90):
                continue
            azimuth, _, length = GEOD.inv(x1, y1, x2, y2)
            if length == 0:
                continue
            mid_x, mid_y, _ = GEOD.fwd(x1, y1, azimuth, length / 2)
            _, _, distance = GEOD.inv(lon, lat, mid_x, mid_y)
            if not (isfinite(length) and isfinite(distance) and length > 0):
                raise ValueError("Invalid geodesic segment")
            weighted.append((distance / 1000, length))
    if not weighted:
        raise ValueError("No nonzero native geometry segments")
    weighted.sort()
    cumulative = list(accumulate(length for _, length in weighted))
    p10, p50, p90 = [weighted[bisect_left(cumulative, q * cumulative[-1])][0] for q in QUANTILES]
    return p10, p50, p90, len(weighted)


def checked_geojson(root: Path, relative: Path, digest: str) -> dict[str, Any]:
    """Read a pinned GeoJSON without following out-of-scope snapshot paths."""
    path = root / relative
    if path.resolve() != root.resolve() / relative:
        raise ValueError(f"Unexpected snapshot path: {relative}")
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"SHA-256 mismatch: {relative}")
    geometry = json.loads(data)
    if geometry["type"] != "FeatureCollection":
        raise ValueError(f"Expected GeoJSON FeatureCollection: {relative}")
    return geometry


def hour_feature(collection: dict[str, Any]) -> dict[str, Any]:
    """Require exactly one source feature at the published five-hour level."""
    features: list[dict[str, Any]] = collection["features"]
    hour = [f for f in features if f["properties"]["HOURS"] == HOUR]
    if len(hour) != 1:
        raise ValueError(f"Expected exactly one native feature at hour {HOUR}")
    return hour[0]


def audit_contour_distance_spread(source_root: Path, events_path: Path, output: Path) -> None:
    """Verify the eight exact app controls and export their native line distances."""
    events: list[dict[str, Any]] = json.loads(events_path.read_text(encoding="utf-8"))["events"]
    controls = [event for event in events if event["layers"] is not None]
    control_ids = {event["event_id"] for event in controls}
    manifest: list[dict[str, Any]] = json.loads(
        (source_root / NATIVE / "manifest.json").read_text(encoding="utf-8")
    )
    by_id: dict[str, dict[str, Any]] = {row["event_id"]: row for row in manifest}
    if not (
        len(control_ids) == len(controls) == len(manifest) == len(by_id) == CONTROL_COUNT
        and control_ids == by_id.keys()
    ):
        raise ValueError(f"Expected {CONTROL_COUNT} unique exact app/native manifest identities")
    rows: list[dict[str, Any]] = []
    for event in sorted(controls, key=lambda event: (event["origin_time_utc"], event["event_id"])):
        event_id: str = event["event_id"]
        if not re.fullmatch(r"[A-Za-z0-9_]+", event_id):
            raise ValueError(f"Unexpected event ID: {event_id}")
        record = by_id[event_id]
        if (record["units"], record["coordinate_order"], record["crs"]) != (
            "hours",
            "longitude, latitude",
            "EPSG:4326 requested from service",
        ):
            raise ValueError(f"Unexpected contour units or coordinate reference: {event_id}")
        processed = NATIVE / f"{event_id}.geojson"
        raw = RAW / "contours-v1" / f"{event_id}.geojson.json"
        if event_id == "official20110311054624120_30":
            raw = RAW / "ttt_contours_2011_tohoku_layer17.geojson"
        if (record["processed_path"], record["local_path"]) != (str(processed), str(raw)):
            raise ValueError(f"Unexpected contour paths: {event_id}")
        native = checked_geojson(source_root, processed, record["processed_sha256"])
        upstream = checked_geojson(source_root, raw, record["raw_sha256"])
        feature = hour_feature(native)
        if feature != hour_feature(upstream):
            raise ValueError(f"Processed hour-{HOUR} feature differs from raw: {event_id}")
        geometry = feature["geometry"]
        if geometry["type"] == "LineString":
            lines = [geometry["coordinates"]]
        elif geometry["type"] == "MultiLineString":
            lines = geometry["coordinates"]
        else:
            raise ValueError(f"Expected native line geometry: {event_id}")
        lon, lat = event["longitude"], event["latitude"]
        p10, p50, p90, count = distance_spread(lon, lat, lines)
        rows.append(
            dict(
                event_id=event_id,
                origin_utc=event["origin_time_utc"],
                source_latitude=lat,
                source_longitude=lon,
                source_layer_label=record["layer_name"],
                source_layer_id=record["layer_id"],
                source_url=record["source_url"],
                published_level_hours=HOUR,
                native_sha256=record["processed_sha256"],
                raw_sha256=record["raw_sha256"],
                segment_count=count,
                p10_km=f"{p10:.3f}",
                p50_km=f"{p50:.3f}",
                p90_km=f"{p90:.3f}",
                spread_p90_minus_p10_km=f"{p90 - p10:.3f}",
            )
        )
    with output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    """Run the descriptive diagnostic against explicit local source paths."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    audit_contour_distance_spread(args.source_root, ROOT / EVENTS, args.output)
    print(f"Described native hour-{HOUR} geometry for {CONTROL_COUNT} events → {args.output}")


if __name__ == "__main__":
    main()
