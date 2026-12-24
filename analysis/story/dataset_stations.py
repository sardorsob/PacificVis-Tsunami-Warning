"""Extract station metadata and coverage from index-pinned descriptive records."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any, cast

from analysis.story.demo_export import COLUMNS, COVERAGE_FIELDS, SPAN_FIELDS
from analysis.story.display_records import PRODUCTS, RELEASE
from analysis.story.events_index import IDENTITY, SAFE_ID, SHA256

STATION_FIELDS = (
    "event_id",
    "station_id",
    "records_schema_version",
    "name",
    "latitude",
    "longitude",
    "horizontal_datum",
    "units",
    "vertical_reference",
    "rows",
    "product",
    "products",
    "sources",
)
RECORDS_RELEASES = {"1": {**RELEASE, "release_id": "tohoku-descriptive-v1"}, "2": RELEASE}
SUPPORT_FIELDS = (
    *COVERAGE_FIELDS,
    "support_kind",
    "cadence_seconds_counts",
    "product_valid_n",
)
WINDOW_FIELDS = ("id", "label", "start_utc", "end_utc_exclusive")


def _objects(value: object, label: str) -> list[dict[str, Any]]:
    if not isinstance(value, list) or any(
        not isinstance(row, dict) for row in cast(list[object], value)
    ):
        raise ValueError(f"invalid records {label}; expected a list of objects")
    return cast(list[dict[str, Any]], value)


def _id(value: object, label: str) -> str:
    if not isinstance(value, str) or re.fullmatch(SAFE_ID, value) is None:
        raise ValueError(f"invalid records {label}")
    return value


def _count(value: object, label: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"invalid records {label}")
    return value


def _sources(station: dict[str, Any]) -> list[dict[str, str]]:
    sources = _objects(station.get("sources", [station["source"]]), "sources")
    if not sources or station["source"] not in sources:
        raise ValueError("records station omits its primary source")
    result: dict[str, dict[str, str]] = {}
    for source in sources:
        sid, digest = _id(source["source_id"], "source_id"), source["sha256"]
        if sid in result or not isinstance(digest, str) or re.fullmatch(SHA256, digest) is None:
            raise ValueError("invalid or duplicate records source")
        result[sid] = {"source_id": sid, "sha256": digest}
    return [result[sid] for sid in sorted(result)]


def _schema_one_coverage(
    data: bytes, station_id: str, row_count: int, windows: set[str]
) -> dict[str, Any]:
    chunk: dict[str, Any] = json.loads(data)
    if (
        chunk.get("schema_version") != "1"
        or chunk.get("station_id") != station_id
        or chunk.get("columns") != COLUMNS
        or not isinstance(chunk.get("rows"), list)
        or len(chunk["rows"]) != row_count
    ):
        raise ValueError("records station chunk identity, schema or row count differs")
    projected: dict[str, Any] = {}
    for key, fields in (
        ("support", SUPPORT_FIELDS),
        ("coverage_spans", SPAN_FIELDS),
        ("gap_blocks", SPAN_FIELDS),
    ):
        rows = _objects(chunk.get(key), key)
        if any(
            row.get("station_id") != station_id or row.get("window_id") not in windows
            for row in rows
        ):
            raise ValueError(f"records station {key} has an unexpected station or window")
        if key == "support" and (
            len(rows) != len(windows)
            or {row["window_id"] for row in rows} != windows
            or next(r["accepted_sample_n"] for r in rows if r["window_id"] == "source_full")
            != row_count
        ):
            raise ValueError("records station support windows or source_full count differ")
        projected[key] = [{field: row[field] for field in fields if field in row} for row in rows]
    return projected


def station_catalog(
    event: dict[str, Any], read: Callable[[str, str, int], bytes]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Use only the pin-verified records manifest and its station assets."""
    ref = event["records"]
    if ref is None:
        return [], []
    bundle = _id(ref["bundle_id"], "bundle_id")
    manifest: dict[str, Any] = json.loads(
        read(f"{bundle}/manifest.json", ref["manifest_sha256"], ref["manifest_bytes"])
    )
    schema = manifest.get("schema_version")
    if schema not in ("1", "2") or manifest.get("evidence_state") != "internal_descriptive_only":
        raise ValueError("unsupported records schema or evidence state")
    if json.dumps(manifest.get("release"), sort_keys=True) != json.dumps(
        RECORDS_RELEASES[schema], sort_keys=True
    ):
        raise ValueError("records release differs from internal descriptive literals")
    if manifest.get("bundle_id") != bundle or manifest.get("event") != {
        key: event[key] for key in IDENTITY
    }:
        raise ValueError("records bundle or event identity differs from index")

    stations: dict[str, dict[str, Any]] = {}
    for station in _objects(manifest.get("stations"), "stations"):
        sid = _id(station.get("station_id"), "station_id")
        if sid in stations:
            raise ValueError("duplicate records station")
        stations[sid] = station
    accounting = manifest["accounting"]
    total = len(stations)
    if total != _count(accounting.get("station_count"), "accounting station_count") or total != (
        event["counts"]["stations"]
    ):
        raise ValueError("records station accounting differs from manifest or index")

    suffix = "json" if schema == "1" else "csv.gz"
    paths = {sid: f"stations/{sid}.{suffix}" for sid in stations}
    assets = _objects(manifest.get("assets"), "assets")
    by_path: dict[str, dict[str, Any]] = {asset["path"]: asset for asset in assets}
    if (
        manifest.get("geometry_path") != "geometry.json"
        or set(by_path) != {"geometry.json", *paths.values()}
        or len(by_path) != len(assets)
        or (
            schema == "2"
            and (
                by_path["geometry.json"].get("content_encoding") != "identity"
                or any(by_path[path].get("content_encoding") != "gzip" for path in paths.values())
            )
        )
    ):
        raise ValueError("records assets differ from the expected station and geometry names")

    rows_field = "observation_count" if schema == "1" else "rows"
    row_counts = {sid: _count(s.get(rows_field), rows_field) for sid, s in stations.items()}
    row_sum = sum(row_counts.values())
    windows: set[str] = set()
    if schema == "1":
        counts = {
            "source_observation_count": row_sum,
            "exported_observation_count": row_sum,
            "rejected_observation_count": 0,
        }
        window_rows = _objects(manifest.get("windows"), "windows")
        windows = {_id(window.get("id"), "window id") for window in window_rows}
        if "source_full" not in windows or len(windows) != len(window_rows):
            raise ValueError("records manifest omits source_full or has duplicate windows")
    else:
        counts = {"rows": row_sum}
    if any(_count(accounting.get(key), f"accounting {key}") != n for key, n in counts.items()):
        raise ValueError("records observation accounting differs from station totals")

    catalog: list[dict[str, Any]] = []
    coverage: list[dict[str, Any]] = []
    for sid, station in sorted(stations.items()):
        path = paths[sid]
        asset = by_path[path]
        data = read(f"{bundle}/{path}", asset["sha256"], asset["bytes"])
        key = {"event_id": event["event_id"], "station_id": sid, "records_schema_version": schema}
        if schema == "1":
            common = {
                # Internal provider match key for _record, not a CSV column.
                "source_id": station["source_id"],
                "horizontal_datum": station["horizontal_datum"],
                "vertical_reference": station["vertical_reference"],
                "product": None,
                "products": [
                    {k: p[k] for k in ("key", "label", "units", "available")}
                    for p in _objects(station.get("products"), "products")
                ],
            }
            support = _schema_one_coverage(data, sid, row_counts[sid], windows)
        else:
            if station.get("product") not in PRODUCTS:
                raise ValueError("unexpected records product")
            common = {
                "display_station_key": station["display_station_key"],
                "horizontal_datum": "unknown",
                "vertical_reference": station["vertical_datum"],
                "product": station["product"],
                "products": None,
            }
            support = {
                "window": {field: manifest["window"][field] for field in WINDOW_FIELDS},
                **{
                    field: station[field]
                    for field in (
                        "coverage_fraction",
                        "coverage_rule_id",
                        "longest_supported_minutes",
                    )
                },
            }
        catalog.append(
            {
                **key,
                **{field: station[field] for field in ("name", "latitude", "longitude", "units")},
                **common,
                "rows": row_counts[sid],
                "sources": _sources(station),
            }
        )
        coverage.append({**key, **support})
    return catalog, coverage
