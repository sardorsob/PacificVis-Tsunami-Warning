"""Build the immutable local descriptive tables from the frozen served story."""

import argparse
import csv
import json
from hashlib import sha256
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import Any, TypedDict, cast

from pyproj import Geod

from analysis.story.arrivals_export import (
    INPUTS,
    RELEASE,
    _record,  # pyright: ignore[reportPrivateUsage]
    validate_arrivals,
)
from analysis.story.dataset_stations import RECORDS_RELEASES, STATION_FIELDS, station_catalog
from analysis.story.events_index import (
    FIELDS,
    _event_counts,  # pyright: ignore[reportPrivateUsage]
    validate_events_index,
)

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "app/demo-public/data"
VERSION = "story-dataset-v1"
DESTINATION = ROOT / "data/processed" / VERSION
DICTIONARY = ROOT / "docs/data/atlas-dataset.md"
INDEX_SHA256 = "1ec0d8ad3e4f570c87a6c681ae067ecc57ca16ca15e22cdd911df95a81985986"
EVENT_FIELDS = (
    *FIELDS, "has_arrivals", "has_records", "has_layers", "ntwc_pairs",
    "ntwc_pairs_with_position", "ntwc_reported", "ncei_reported", "stations", "reported_per_hour",
)
REPORT_FIELDS = (
    "event_id", "report_id", "source", "site_id", "place_text", "gauge_kind", "reported_minutes",
    "reported_origin", "reported_utc", "reported_text", "origin_offset_seconds",
    "estimate_minutes", "estimate_utc", "estimate_text", "reported_minus_estimate_minutes",
    "source_flags", "source_id", "source_sha256",
)
PLACE_FIELDS = (
    "event_id", "site_id", "label", "position_status", "latitude", "longitude", "distance_km",
    "record_station_id", "record_link",
)


class Fingerprint(TypedDict):
    path: str
    sha256: str
    bytes: int


def _fingerprint(path: str, data: bytes) -> Fingerprint:
    return {"path": path, "sha256": sha256(data).hexdigest(), "bytes": len(data)}


def _unredirected(path: Path) -> Path:
    absolute = path.absolute()
    if absolute != absolute.resolve():
        raise ValueError(f"redirected path (symlink or traversal): {path}")
    return absolute


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)


def _cell(value: object) -> object:
    if type(value) in (bool, dict, list):
        return _json(value)
    return value


def _write_csv(path: Path, fields: tuple[str, ...], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(fields)
        writer.writerows([_cell(row[k]) for k in fields] for row in rows)


def build(source: Path, destination: Path) -> Path:
    """Make and verify a complete package before moving it into an unused destination."""
    source = _unredirected(source)
    destination = _unredirected(destination)
    if any(destination.is_relative_to(p) for p in (source, ROOT / "app", ROOT / "public")):
        raise ValueError(f"dataset must stay outside served and public paths: {destination}")
    if destination.exists():
        raise FileExistsError(destination)

    inputs: dict[str, Fingerprint] = {}

    def read(relative: str, digest: str, size: int | None = None) -> bytes:
        name = PurePosixPath(relative)
        if name.is_absolute() or ".." in name.parts or not name.parts or str(name) != relative:
            raise ValueError(f"invalid relative asset path: {relative!r}")
        path = _unredirected(source / name)
        if not path.is_file():
            raise ValueError(f"missing or non-regular served asset: {relative}")
        data = path.read_bytes()
        fingerprint = _fingerprint(relative, data)
        if fingerprint["sha256"] != digest or (size is not None and fingerprint["bytes"] != size):
            raise ValueError(f"served byte count or SHA-256 mismatch: {relative}")
        if inputs.setdefault(relative, fingerprint) != fingerprint:
            raise ValueError(f"inconsistent pins for served asset: {relative}")
        return data

    index: dict[str, Any] = json.loads(read("events.json", INDEX_SHA256))
    validate_events_index(index)
    basemap = index["basemap"]
    read(basemap["path"], basemap["sha256"], basemap["bytes"])
    events: list[dict[str, Any]] = []
    reports: list[dict[str, Any]] = []
    places: list[dict[str, Any]] = []
    stations: list[dict[str, Any]] = []
    coverage: list[dict[str, Any]] = []
    historical_pins: list[dict[str, str]] = []
    geod = Geod(ellps="WGS84")
    event: dict[str, Any]
    for event in index["events"]:
        event_id = event["event_id"]
        layers = event["layers"]
        if layers is not None:
            read(f"{layers['bundle_id']}/manifest.json", layers["manifest_sha256"],
                 layers["manifest_bytes"])
        station_rows, station_coverage = station_catalog(event, read)
        station_ids = {row["station_id"] for row in station_rows}
        if len(station_ids) != len(station_rows):
            raise ValueError(f"duplicate station ID: {event_id}")
        stations.extend(station_rows)
        coverage.extend(station_coverage)
        arrivals: dict[str, Any] | None = None
        ref = event["arrivals"]
        records = event["records"]
        if ref is not None:
            raw = read(ref["path"], ref["sha256"], ref["bytes"])
            arrivals = cast(dict[str, Any], json.loads(raw))
            validate_arrivals(arrivals)
            if (arrivals["event_id"], arrivals["origin_time_utc"]) != (
                event_id, event["origin_time_utc"],
            ):
                raise ValueError(f"arrivals event or origin mismatch: {event_id}")
            recorded = {
                fp["path"]: fp["sha256"] for fp in arrivals["input_fingerprints"]
                if fp["path"] not in INPUTS
            }
            expected: dict[str, str] = {} if records is None else {
                f"app/demo-public/data/{records['bundle_id']}/manifest.json":
                    records["manifest_sha256"],
            }
            if recorded.keys() != expected.keys():
                raise ValueError(f"arrivals records manifest mismatch: {event_id}")
            for path, current in expected.items():
                historical = recorded[path]
                if historical != current:
                    historical_pins.append({
                        "event_id": event_id, "path": path.removeprefix("app/demo-public/data/"),
                        "historical_sha256": historical, "current_sha256": current,
                    })
            for place in arrivals["places"]:
                record = place["record"]
                if record != _record(
                    place["site_id"], place["latitude"], place["longitude"], station_rows, geod,
                ):
                    raise ValueError(f"station link mismatch: {event_id}/{place['site_id']}")
                places.append({"event_id": event_id, **place,
                               "record_station_id": record["station_id"] if record else None,
                               "record_link": record["link"] if record else None})
            reports.extend({"event_id": event_id, **report} for report in arrivals["reports"])
        if _event_counts(arrivals, len(station_rows)) != event["counts"]:
            raise ValueError(f"event counts mismatch: {event_id}")
        events.append(event | event["counts"] | {
            "has_arrivals": ref is not None,
            "has_records": records is not None,
            "has_layers": layers is not None,
        })

    with TemporaryDirectory(prefix=f".{destination.name}-", dir=destination.parent) as staging:
        package = Path(staging)
        _write_csv(package / "events.csv", EVENT_FIELDS, events)
        _write_csv(package / "reports.csv", REPORT_FIELDS, reports)
        _write_csv(package / "places.csv", PLACE_FIELDS, places)
        _write_csv(package / "stations.csv", STATION_FIELDS, stations)
        (package / "coverage.json").write_text(_json(coverage) + "\n", encoding="utf-8")
        (package / "DATA_DICTIONARY.md").write_bytes(DICTIONARY.read_bytes())
        manifest = {
            "schema_version": "1",
            "dataset_version": VERSION,
            "evidence_state": "internal_descriptive_only",
            "counts": {
                "events": len(events), "reports": len(reports), "places": len(places),
                "stations": len(stations), "coverage": len(coverage),
            },
            "restrictions": {
                "public_release_allowed": False,
                "arrival_comparison_allowed": False,
                "physical_arrival_records_released": 0,
                "reported_times_release": RELEASE,
                "records_releases": RECORDS_RELEASES,
            },
            "inputs": [inputs[key] for key in sorted(inputs)],
            "historical_records_fingerprints": historical_pins,
            "outputs": [
                _fingerprint(path.name, path.read_bytes()) for path in sorted(package.iterdir())
            ],
        }
        (package / "manifest.json").write_text(_json(manifest) + "\n", encoding="utf-8")
        if _unredirected(destination).exists():
            raise FileExistsError(destination)
        package.rename(destination)
    return destination


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    print(build(SOURCE, DESTINATION))


if __name__ == "__main__":
    main()
