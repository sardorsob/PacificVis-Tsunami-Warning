"""Read-only queries over the reviewed, local descriptive atlas snapshot."""

import csv
import io
import json
import math
import os
import stat
import unicodedata
from collections import Counter
from collections.abc import Callable
from contextlib import ExitStack
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from typing import Any, cast

V1_DATASET_DIR = Path(__file__).absolute().parents[1] / "data/processed/story-dataset-v1"
V1_MANIFEST_SHA256 = "563bdf9bca33e477d73dca3e3065f7dd23fb8e9b1d12cb39fec61a465ba5ef76"
V2_DATASET_DIR = V1_DATASET_DIR.with_name("story-dataset-v2")
V2_MANIFEST_SHA256 = "69bf6fbe373b0f53dc287e3e1ae5bcd79d2d276dc29df25abd2705aeee50747a"
_OUTPUTS = {
    "DATA_DICTIONARY.md",
    "coverage.json",
    "events.csv",
    "places.csv",
    "reports.csv",
    "stations.csv",
}
_MAX_QUERY_LENGTH = 128

# Values have different shapes across tables and across native coverage schemas.
type Row = dict[str, Any]


def _float(value: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("Non-finite number.")
    return result


def _json(value: str | bytes) -> Any:
    return json.loads(value, parse_float=_float, parse_constant=_float)


def _bool(value: str) -> bool:
    return {"true": True, "false": False}[value]


def _columns(*groups: tuple[Callable[[str], Any], str]) -> dict[str, Callable[[str], Any]]:
    return {name: parse for parse, names in groups for name in names.split()}


_CSV = {
    "events": _columns(
        (str, "event_id label origin_time_utc magnitude_type"),
        (_float, "latitude longitude magnitude"),
        (int, "ntwc_pairs ntwc_pairs_with_position ntwc_reported ncei_reported stations"),
        (_bool, "has_arrivals has_records has_layers"),
        (_json, "reported_per_hour"),
    ),
    "reports": _columns(
        (
            str,
            "event_id report_id source site_id place_text gauge_kind reported_origin "
            "reported_utc reported_text estimate_utc estimate_text source_id source_sha256",
        ),
        (
            _float,
            "reported_minutes origin_offset_seconds estimate_minutes "
            "reported_minus_estimate_minutes",
        ),
        (_json, "source_flags"),
    ),
    "places": _columns(
        (str, "event_id site_id label position_status record_station_id record_link"),
        (_float, "latitude longitude distance_km"),
    ),
    "stations": _columns(
        (
            str,
            "event_id station_id records_schema_version name horizontal_datum units "
            "vertical_reference product",
        ),
        (_float, "latitude longitude"),
        (int, "rows"),
        (_json, "products sources"),
    ),
}


_V2_CSV = {
    **_CSV,
    "events": {
        **_CSV["events"],
        **_columns(
            (str, "cohort noaa_event_id map_family"), (int, "report_count"), (_json, "map_modes")
        ),
    },
    "reports": {**_CSV["reports"], "ncei_fields": _json},
}


def _read(directory: int, name: str, limit: int) -> bytes:
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ValueError("Invalid atlas file.")
        return stream.read(limit + 1)


def verified_v1() -> tuple[Row, dict[str, bytes]]:
    """Read the original immutable inputs for an offline expansion or a v1 replay."""
    return _verified_snapshot(V1_DATASET_DIR, V1_MANIFEST_SHA256)


def _verified_snapshot(folder: Path, digest: str) -> tuple[Row, dict[str, bytes]]:
    # Pin directory descriptors as well as bytes; no component can redirect a read.
    folder = folder.absolute()
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    with ExitStack() as stack:
        directory = os.open(folder.anchor, flags)
        stack.callback(os.close, directory)
        for component in folder.parts[1:]:
            directory = os.open(component, flags, dir_fd=directory)
            stack.callback(os.close, directory)

        raw = _read(directory, "manifest.json", 128 * 1024)
        if sha256(raw).hexdigest() != digest:
            raise ValueError("Unexpected atlas manifest.")
        manifest = cast(Row, _json(raw))
        entries: list[Row] = manifest["outputs"]
        if len(entries) != len(_OUTPUTS) or {item["path"] for item in entries} != _OUTPUTS:
            raise ValueError("Invalid atlas manifest outputs.")

        verified: dict[str, bytes] = {}
        for item in entries:
            name: str = item["path"]
            size: int = item["bytes"]
            if type(size) is not int or size < 0:
                raise ValueError("Invalid atlas file size.")
            data = _read(directory, name, size)
            if len(data) != size or sha256(data).hexdigest() != item["sha256"]:
                raise ValueError("Atlas file does not match its manifest.")
            verified[name] = data
    return manifest, verified


def _rows(data: bytes, columns: dict[str, Callable[[str], Any]]) -> list[Row]:
    reader = csv.reader(io.StringIO(data.decode("utf-8"), newline=""), strict=True)
    header = next(reader)
    if len(header) != len(columns) or set(header) != columns.keys():
        raise ValueError("Invalid atlas CSV header.")
    return [
        {
            name: columns[name](value) if value else None
            for name, value in zip(header, values, strict=True)
        }
        for values in reader
    ]


def _key(row: Row, field: str) -> str:
    value = row[field]
    if not isinstance(value, str) or not value:
        raise ValueError("Invalid atlas key.")
    return value


def _index(rows: list[Row], *fields: str) -> dict[tuple[str, ...], Row]:
    indexed = {tuple(_key(row, field) for field in fields): row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError("Duplicate atlas key.")
    return indexed


def _fold(value: str) -> str:
    return "".join(
        char
        for char in unicodedata.normalize("NFD", value.casefold())
        if not unicodedata.combining(char)
    )


class Atlas:
    """Query a verified snapshot without modifying it or turning reports into observations."""

    def __init__(self, manifest: Row, tables: dict[str, list[Row]], coverage: list[Row]) -> None:
        if (
            (manifest["dataset_version"], manifest["schema_version"])
            not in {("story-dataset-v1", "1"), ("story-dataset-v2", "2")}
            or manifest["evidence_state"] != "internal_descriptive_only"
            or manifest["restrictions"]["public_release_allowed"] is not False
            or manifest["restrictions"]["arrival_comparison_allowed"] is not False
        ):
            raise ValueError("Invalid atlas metadata.")
        self._metadata = {
            key: manifest[key] for key in ("dataset_version", "evidence_state", "restrictions")
        }
        self._schema: str = manifest["schema_version"]
        self._tables = tables
        self._counts = {
            **{name: len(rows) for name, rows in tables.items()},
            "coverage": len(coverage),
        }
        if self._counts != manifest["counts"]:
            raise ValueError("Invalid atlas row counts.")

        events = _index(tables["events"], "event_id")
        self._events = {key[0] for key in events}
        for row in tables["events"]:
            _key(row, "label")
        for name, field in (("reports", "report_id"), ("places", "site_id")):
            if any(key[0] not in self._events for key in _index(tables[name], "event_id", field)):
                raise ValueError("Missing atlas event key.")

        sites = {(row["event_id"], row["site_id"]) for row in tables["places"]}
        if any(
            row["site_id"] is not None and (row["event_id"], row["site_id"]) not in sites
            for row in tables["reports"]
        ):
            raise ValueError("Unknown report position.")
        stations = _index(tables["stations"], "event_id", "station_id")
        self._coverage = _index(coverage, "event_id", "station_id")
        schemas = {"1", "2"}
        if self._schema == "2":
            schemas.add("kamchatka-2025")
            self._validate_extension()
        if stations.keys() != self._coverage.keys() or any(
            key[0] not in self._events
            or row["records_schema_version"] not in schemas
            or row["records_schema_version"] != self._coverage[key]["records_schema_version"]
            for key, row in stations.items()
        ):
            raise ValueError("Invalid station coverage keys.")

    def _validate_extension(self) -> None:
        events = self._tables["events"]
        report_counts = Counter(row["event_id"] for row in self._tables["reports"])
        station_counts = Counter(row["event_id"] for row in self._tables["stations"])
        for event in events:
            eid = event["event_id"]
            if (
                event["cohort"] not in {"original", "extension"}
                or event["report_count"] != report_counts[eid]
                or event["stations"] != station_counts[eid]
                or (event["cohort"] == "extension") != (event["noaa_event_id"] is not None)
            ):
                raise ValueError("Event inventory mismatch.")
        for key, entry in self._coverage.items():
            if entry["records_schema_version"] == "kamchatka-2025" and (
                key[0] != "us6000qw60"
                or entry["time_basis"] != "unknown"
                or entry["playback_allowed"] is not False
            ):
                raise ValueError("Invalid station inventory.")

    def _response(self, **fields: Any) -> Row:
        return deepcopy({**self._metadata, **fields})

    def _require_event(self, event_id: str) -> None:
        if type(event_id) is not str or event_id not in self._events:
            raise ValueError("Unknown event ID.")

    def describe(self) -> Row:
        result = self._response(schema_version=self._schema, counts=self._counts)
        if self._schema == "2":
            result["cohorts"] = dict(Counter(e["cohort"] for e in self._tables["events"]))
            result["limitations"] = [
                "The selections differ. Report counts cannot establish trends.",
                "A report can lack a duration. Arrival and maximum components are separate.",
                "Kamchatka station files are inventory only. The time basis is unresolved.",
            ]
        return result

    def events(self, query: str | None = None, limit: int | None = None, offset: int = 0) -> Row:
        rows = self._tables["events"]
        if query is not None:
            if type(query) is not str or len(query) > _MAX_QUERY_LENGTH:
                raise ValueError("Search query must be text of at most 128 characters.")
            needle = _fold(query.strip())
            rows = [row for row in rows if self._matches(row, needle)]
        if limit is None and type(offset) is int and offset == 0:
            return self._response(rows=rows, total=len(rows))
        return self._slice(rows, 20 if limit is None else limit, offset)

    def _matches(self, row: Row, needle: str) -> bool:
        label = _fold(row["label"])
        identifier = _fold(row["event_id"])
        if self._schema == "1":
            return needle in label or needle in identifier
        if needle == identifier or needle == row["noaa_event_id"]:
            return True
        # Match year and date on the origin, never an incidental run of digits in an ID.
        if needle and not needle.isdecimal() and needle in identifier:
            return True
        return all(
            word in label or row["origin_time_utc"].startswith(word) or word == identifier
            for word in needle.split()
        )

    def _slice(self, rows: list[Row], limit: int, offset: int) -> Row:
        if type(limit) is not int or not 1 <= limit <= 50:
            raise ValueError("Limit must be an integer between 1 and 50.")
        if type(offset) is not int or offset < 0:
            raise ValueError("Offset must be a nonnegative integer.")
        return self._response(
            rows=rows[offset : offset + limit], total=len(rows), offset=offset, limit=limit
        )

    def _page(
        self, table: str, event_id: str, limit: int, offset: int, source: str | None = None
    ) -> Row:
        self._require_event(event_id)
        rows = [
            row
            for row in self._tables[table]
            if row["event_id"] == event_id and (source is None or row["source"] == source)
        ]
        return self._slice(rows, limit, offset)

    def reports(
        self, event_id: str, source: str | None = None, limit: int = 20, offset: int = 0
    ) -> Row:
        if source is not None and (type(source) is not str or source not in ("ntwc", "ncei")):
            raise ValueError("Source must be ntwc or ncei.")
        return self._page("reports", event_id, limit, offset, source)

    def places(self, event_id: str, limit: int = 20, offset: int = 0) -> Row:
        return self._page("places", event_id, limit, offset)

    def stations(self, event_id: str, limit: int = 20, offset: int = 0) -> Row:
        return self._page("stations", event_id, limit, offset)

    def coverage(self, event_id: str, station_id: str) -> Row:
        self._require_event(event_id)
        if type(station_id) is not str or (event_id, station_id) not in self._coverage:
            raise ValueError("Unknown station ID for this event.")
        return self._response(coverage=self._coverage[event_id, station_id])


def load(version: str = "v2") -> Atlas:
    """Load only the pinned local dataset; do not rebuild, fetch, or follow redirects."""
    if version not in ("v1", "v2"):
        raise ValueError("Select v1 or v2.")
    try:
        if version == "v1":
            manifest, files = verified_v1()
            schema = _CSV
        else:
            manifest, files = _verified_snapshot(V2_DATASET_DIR, V2_MANIFEST_SHA256)
            schema = _V2_CSV
        if manifest["dataset_version"] != "story-dataset-" + version:
            raise ValueError("Unexpected snapshot version.")
        tables = {name: _rows(files[f"{name}.csv"], columns) for name, columns in schema.items()}
        coverage = cast(list[Row], _json(files["coverage.json"]))
        return Atlas(manifest, tables, coverage)
    except FileNotFoundError:
        raise ValueError(
            f"Atlas {version} snapshot missing or incomplete. See the local dataset build recipe."
        ) from None
    except (
        AttributeError,
        OSError,
        ValueError,
        TypeError,
        KeyError,
        StopIteration,
        OverflowError,
        RecursionError,
        csv.Error,
    ):
        raise ValueError("Atlas snapshot failed verification.") from None
