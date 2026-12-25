"""Build the private 106-event snapshot from the verified v1 and frozen local sources."""

import argparse
import csv
import io
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from analysis.story.modern_evidence import (
    KAMCHATKA,
    STATION_SCHEMA,
    Row,
    check_inventory,
    report,
    station,
)
from pipeline import atlas_dataset
from scripts.story import build_dataset as v1
from scripts.story import modern_catalog, modern_reports, modern_stations
from scripts.story.build_dataset import (
    _fingerprint,  # pyright: ignore[reportPrivateUsage]
    _json,  # pyright: ignore[reportPrivateUsage]
    _unredirected,  # pyright: ignore[reportPrivateUsage]
    _write_csv,  # pyright: ignore[reportPrivateUsage]
)

ROOT = v1.ROOT
VERSION = "story-dataset-v2"
DESTINATION = ROOT / "data/processed" / VERSION
DICTIONARY = ROOT / "docs/data/atlas-dataset-v2.md"
RECEIPTS = ROOT / "artifacts/eda/story/modern-v1"
SCREENED = ROOT / "app/atlas/screened.json"
PINS = {
    SCREENED: "317551d76817a2ad2d610ad6f2a3261f6130f3059c48f061dff8f8c5a96e8704",
    RECEIPTS / "reports.jsonl": "5357a9147a1cd6cb86993ac81a527d1bdc4fa58f3824982fa98461fc6ef25890",
    RECEIPTS / "stations.jsonl": "de49b2b05fb695fdf9a7ef928ac0750556919b0950e853bf315cfc52b2729e02",
}
FIELDS = {
    "events": (
        *v1.EVENT_FIELDS,
        "cohort",
        "noaa_event_id",
        "report_count",
        "map_family",
        "map_modes",
    ),
    "reports": (*v1.REPORT_FIELDS, "ncei_fields"),
    "places": v1.PLACE_FIELDS,
    "stations": v1.STATION_FIELDS,
}
TOTALS = {"events": 106, "reports": 3594, "places": 3212, "stations": 347, "coverage": 347}


def _read(path: Path, digest: str, inputs: list[Row], url: str | None = None) -> bytes:
    if not _unredirected(path).is_file():
        raise ValueError(f"Missing regular snapshot input: {path.name}")
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Changed input: {path.name}")
    inputs.append(dict(_fingerprint(str(path.relative_to(ROOT)), data), url=url))
    return data


def _inventory(name: str, inputs: list[Row]) -> list[Row]:
    path = RECEIPTS / name
    return [json.loads(line) for line in _read(path, PINS[path], inputs).splitlines()]


def _reports(
    event: Row, receipt: Row, inputs: list[Row], seen: set[int]
) -> tuple[list[Row], list[Row]]:
    reports: list[Row] = []
    places: list[Row] = []
    source = str(event["noaa"])
    pages = receipt["pages"]
    if receipt["source"] != source or receipt["count"] != event["reports"]:
        raise ValueError("Report receipt does not match event")
    for page in range(1, len(pages) + 1):
        name = f"{source}-{page}.json"
        if name not in pages:
            raise ValueError("Missing report page pin")
        url = f"{modern_reports.BASE}?tsunamiEventId={source}&page={page}"
        data = _read(modern_reports.DIRECTORY / name, pages[name], inputs, url)
        obj = json.loads(data)
        if (obj["page"], obj["totalPages"], obj["totalItems"]) != (
            page,
            len(pages),
            receipt["count"],
        ):
            raise ValueError("Incomplete report pages")
        for item in obj["items"]:
            if item["id"] in seen:
                raise ValueError("Duplicate NCEI report")
            seen.add(item["id"])
            row, place = report(event, item, name, pages[name])
            reports.append(row)
            if place:
                places.append(place)
    check_inventory(reports, receipt)
    return reports, places


def _stations(inputs: list[Row]) -> tuple[list[Row], list[Row]]:
    stations: list[Row] = []
    coverage: list[Row] = []
    for receipt in _inventory("stations.jsonl", inputs):
        name = receipt["file"]
        path = modern_stations.FOLDER / name
        url = modern_stations.BASE + name
        _read(path, receipt["sha256"], inputs, url)
        if json.loads(modern_stations.audit(path)) != receipt:
            raise ValueError("Changed station accounting")
        info, support = station(receipt, url)
        stations.append(info)
        coverage.append(support)
    if len({row["station_id"] for row in stations}) != len(stations) or len(stations) != 86:
        raise ValueError("Incorrect Kamchatka station inventory")
    return stations, coverage


def _extension_event(event: Row, origin: dict[str, str], reports: list[Row], stations: int) -> Row:
    if (
        origin["time"],
        float(origin["latitude"]),
        float(origin["longitude"]),
        float(origin["mag"]),
        int(origin["noaa"]),
        int(origin["reports"]),
    ) != (
        event["utc"],
        event["lat"],
        event["lon"],
        event["magnitude"],
        event["noaa"],
        len(reports),
    ):
        raise ValueError("Origin or report count differs from public index")
    durations = [r["reported_minutes"] for r in reports if r["reported_minutes"] is not None]
    hourly = Counter(int(minutes // 60) for minutes in durations if 0 <= minutes < 1800)
    return dict(
        event_id=event["id"],
        label=event["label"],
        origin_time_utc=event["utc"],
        latitude=event["lat"],
        longitude=event["lon"],
        magnitude=event["magnitude"],
        magnitude_type=origin["magType"],
        stations=stations,
        ncei_reported=len(durations),
        reported_per_hour={"ntwc": None, "ncei": [hourly[h] for h in range(30)]},
        has_arrivals=None,
        has_records=None,
        has_layers=None,
        ntwc_pairs=None,
        ntwc_pairs_with_position=None,
        ntwc_reported=None,
    )


def assemble() -> tuple[dict[str, list[Row]], Row]:
    legacy, files = atlas_dataset.verified_v1()
    # Copy the old cell strings exactly, including the native nested coverage fields.
    tables: dict[str, list[Row]] = {
        name: list(csv.DictReader(io.StringIO(files[f"{name}.csv"].decode(), newline="")))
        for name in FIELDS
    }
    tables["coverage"] = json.loads(files["coverage.json"])
    for row in tables["reports"]:
        row["ncei_fields"] = None
    original = {r["event_id"]: r for r in tables["events"]}
    previous_counts = Counter(r["event_id"] for r in tables["reports"])
    inputs: list[Row] = []
    public = json.loads(_read(SCREENED, PINS[SCREENED], inputs))["events"]
    for name, (url, pin) in modern_catalog.SOURCES.items():
        _read(modern_catalog.RAW / name, pin, inputs, url)
    origins = {r["id"]: r for r in modern_catalog.catalog()}
    receipts = {r["event"]: r for r in _inventory("reports.jsonl", inputs)}
    if (
        len(original) != 49
        or len(origins) != 57
        or original.keys() & origins.keys()
        or origins.keys() != receipts.keys()
        or len(public) != 106
        or {e["id"] for e in public} != original.keys() | origins.keys()
        or origins[KAMCHATKA]["noaa"] != "6044"
    ):
        raise ValueError("Event sets do not reconcile")
    stations, coverage = _stations(inputs)
    tables["stations"].extend(stations)
    tables["coverage"].extend(coverage)
    seen: set[int] = set()
    for event in public:
        eid = event["id"]
        if eid in original:
            row = original[eid]
            if (
                row["label"],
                row["origin_time_utc"],
                float(row["latitude"]),
                float(row["longitude"]),
            ) != (event["label"], event["utc"], event["lat"], event["lon"]):
                raise ValueError("Legacy event metadata changed")
            count = previous_counts[eid]
        else:
            reports, places = _reports(event, receipts[eid], inputs, seen)
            count = len(reports)
            row = _extension_event(
                event, origins[eid], reports, len(stations) if eid == KAMCHATKA else 0
            )
            tables["events"].append(row)
            tables["reports"].extend(reports)
            tables["places"].extend(places)
        row.update(
            cohort="original" if eid in original else "extension",
            noaa_event_id=event.get("noaa"),
            report_count=count,
            map_family=event["family"],
            map_modes=event["modes"],
        )
    counts = {name: len(rows) for name, rows in tables.items()}
    if counts != TOTALS or len(seen) != 1683:
        raise ValueError("Unexpected combined row counts")
    restrictions = legacy["restrictions"]
    restrictions["records_releases"][STATION_SCHEMA] = {
        "scope": "inventory_only",
        "time_basis": "unknown",
        "playback_allowed": False,
        "public_release_allowed": False,
    }
    return tables, {
        "dataset_version": VERSION,
        "schema_version": "2",
        "counts": counts,
        "evidence_state": legacy["evidence_state"],
        "restrictions": restrictions,
        "base": {
            "dataset_version": v1.VERSION,
            "manifest_sha256": atlas_dataset.V1_MANIFEST_SHA256,
            "counts": legacy["counts"],
        },
        "extension": {
            "snapshot_date_utc": "2026-12-25",
            "events": 57,
            "reports": len(seen),
            "station_files": len(stations),
            "selection": "NCEI Pacific 81–89, cause 1, validity 4, M>=6.5, reviewed USGS match",
            "redistribution": "withheld",
            "position_datum": "unknown",
        },
        "inputs": sorted(inputs, key=lambda entry: entry["path"]),
    }


def build(destination: Path = DESTINATION) -> Path:
    destination = _unredirected(destination)
    if any(
        destination.is_relative_to(ROOT / name)
        for name in ("app", "public", "site", "data/raw", "data/processed/story-dataset-v1")
    ):
        raise ValueError("Refusing public or source destination")
    if destination.exists():
        raise FileExistsError(destination)
    tables, manifest = assemble()
    with TemporaryDirectory(dir=destination.parent, prefix=".atlas-106-") as staging:
        folder = Path(staging)
        for name, fields in FIELDS.items():
            _write_csv(folder / f"{name}.csv", fields, tables[name])
        (folder / "coverage.json").write_text(_json(tables["coverage"]) + "\n", encoding="utf-8")
        (folder / "DATA_DICTIONARY.md").write_bytes(_unredirected(DICTIONARY).read_bytes())
        manifest["outputs"] = [
            _fingerprint(p.name, p.read_bytes()) for p in sorted(folder.iterdir())
        ]
        (folder / "manifest.json").write_text(_json(manifest) + "\n", encoding="utf-8")
        digest = sha256((folder / "manifest.json").read_bytes()).hexdigest()
        if digest != atlas_dataset.V2_MANIFEST_SHA256:
            raise ValueError("Rebuilt snapshot differs from the reviewed v2 manifest")
        if _unredirected(destination).exists():
            raise FileExistsError(destination)
        folder.rename(destination)
    return destination


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(build())


if __name__ == "__main__":
    main()
