"""Audit source header evidence for the 22 recovery event/code pairs."""

import argparse
import csv
import json
import re
from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime
from hashlib import sha256
from math import isfinite
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
RECOVERY = Path(
    "artifacts/eda/story/contour-coverage/2026-12-16__1704__contour-coverage__84125d5/recovery.csv"
)
MANIFEST = Path("data/processed/arrival-waveforms/foundation-v5/manifest.json")
HEADER_FIELDS = (
    "header_name",
    "header_station_id",
    "header_provider",
    "header_sampling_mode",
    "header_latitude",
    "header_longitude",
    "header_record_date",
    "header_sensor",
    "header_units",
    "header_time_basis",
    "header_cadence",
    "header_datum",
    "header_relay",
    "header_processing",
    "header_deployment_epoch",
)
UNKNOWN = {"", "-", "none", "unknown", "n/a", "null"}
type Pair = tuple[str, str, str]
type Record = dict[str, Any]


def recovery_pairs(path: Path) -> set[Pair]:
    pairs: set[Pair] = set()
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if int(row["app_stations"]) != 0:
                continue
            for label in filter(None, row["other_series_codes_not_verified_sites"].split(";")):
                provider, code = label.split(":", 1)
                if provider.casefold().replace("-", "") != "coops":
                    pairs.add((row["event_id"], provider, code))
    return pairs


def read_header(raw: bytes) -> dict[str, str | float]:
    first, second, *_ = raw.splitlines()
    name, station_id, provider, mode, lat, lon, date = first.decode("ascii").split()
    sensor, unit, time, cadence, cadence_unit, datum, relay, processing = second.decode(
        "ascii"
    ).split()
    latitude, longitude = float(lat), float(lon)
    if not (
        isfinite(latitude)
        and isfinite(longitude)
        and -90 <= latitude <= 90
        and -180 <= longitude <= 180
    ):
        raise ValueError("Invalid coordinate range")
    date = datetime.strptime(date, "%Y%m%d").date().isoformat()
    return dict(
        zip(
            HEADER_FIELDS,
            (
                name,
                station_id,
                provider,
                mode,
                latitude,
                longitude,
                date,
                sensor,
                unit,
                time,
                f"{cadence} {cadence_unit}",
                datum,
                relay,
                processing,
                "",
            ),
            strict=True,
        )
    )


def source_evidence(source_root: Path, source: Record, provider: str, code: str) -> Record:
    flags = {"deployment_epoch_unverified", "coordinate_crs_unverified", "reuse_unreviewed"}
    header: dict[str, str | float] = dict.fromkeys(HEADER_FIELDS, "")
    relative = source.get("raw_path", "")
    digest = source.get("source_sha256", "")
    disposition = source.get("processing_status", "")
    acquisition = source.get("acquisition_status", "")
    observed = ""
    path = (source_root / relative).resolve()
    if not path.is_relative_to((source_root / "data/raw").resolve()):
        status = "missing_or_out_of_scope_path"
    elif not path.is_file():
        status = "not_found"
    else:
        raw = path.read_bytes()
        observed = sha256(raw).hexdigest()
        status = (
            "expected_hash_missing" if not digest else "match" if observed == digest else "mismatch"
        )
        if status == "match":
            try:
                header = read_header(raw)
            except ValueError:
                flags.add("header_unparsed")
    if status != "match":
        flags.add("source_bytes_unverified")
    if acquisition not in {"downloaded", "cached"} or disposition != "normalized_source_samples":
        flags.add("unexpected_source_disposition")
    for key in ("station_id", "name", "sensor", "units", "datum"):
        if str(header[f"header_{key}"]).casefold() in UNKNOWN:
            flags.add(f"missing_{key}")
    if header["header_provider"] and header["header_provider"] != provider:
        flags.add("provider_disagrees_with_coverage")
    if header["header_time_basis"] and header["header_time_basis"] != "UTC":
        flags.add("clock_basis_not_utc")
    link = re.fullmatch(r"(?P<code>\w+)_(?P<sensor>\w+)_(?P<year>\d{4})\.(?P<day>\d{3})", path.name)
    if link and header["header_record_date"]:
        if f"ntwc-{link['code']}" != code:
            flags.add("filename_code_disagrees_with_coverage")
        date = datetime.fromisoformat(str(header["header_record_date"]))
        if date.strftime("%Y.%j") != f"{link['year']}.{link['day']}":
            flags.add("filename_day_disagrees_with_header")
    if not link:
        flags.add("filename_identity_unparsed")
    return dict(
        raw_path=relative,
        acquisition_status=acquisition,
        source_disposition=disposition,
        expected_sha256=digest,
        observed_sha256=observed,
        sha256_status=status,
        source_url=source.get("source_url", ""),
        filename_sensor_code=link["sensor"] if link else "",
        source_window_start_utc=source.get("window_start_utc", ""),
        source_window_stop_utc=source.get("window_stop_utc", ""),
        source_first_timestamp_utc=source.get("first_timestamp_utc", ""),
        source_last_timestamp_utc=source.get("last_timestamp_utc", ""),
        **header,
        flags=flags,
    )


def audit(
    source_root: Path, pairs: set[Pair], coverage: Iterable[Record], sources: Iterable[Record]
) -> list[Record]:
    events = {p[0] for p in pairs}
    by_source: dict[tuple[str, str], Record] = {}
    for source in sources:
        if source.get("event_id") not in events:
            continue
        key = source["event_id"], source["source_id"]
        if key in by_source:
            raise ValueError(f"Duplicate manifest source: {key}")
        by_source[key] = source
    grouped: dict[Pair, list[Record]] = defaultdict(list)
    for series in coverage:
        key = series["event_id"], series["provider"], series["station_key"]
        if (
            key in pairs
            and series["purpose"] == "event_window"
            and not series["display_eligible"]
            and series["coverage_fraction"] >= 0.8
            and series["longest_supported_minutes"] >= 60
        ):
            grouped[key].append(series)
    if set(grouped) != pairs:
        missing = sorted(pairs - grouped.keys())
        raise ValueError(f"Recovery codes absent from qualifying coverage: {missing}")
    rows: list[Record] = []
    by_code: dict[str, list[Record]] = defaultdict(list)
    for (event, provider, code), series_group in sorted(grouped.items()):
        for series in series_group:
            for source_id in sorted(set(series["source_ids"])):
                row = dict(
                    event_id=event,
                    provider=provider,
                    series_code=code,
                    source_id=source_id,
                    identity_status=series.get("identity_status", ""),
                    disposition="candidate_only",
                    window_start_utc=series.get("window_start_utc", ""),
                    window_stop_utc=series.get("window_stop_utc", ""),
                    coverage_fraction=series["coverage_fraction"],
                    longest_supported_minutes=series["longest_supported_minutes"],
                    usable_bins=series.get("usable_bins", ""),
                    expected_bins=series.get("expected_bins", ""),
                    coverage_sensor=series.get("sensor", ""),
                    coverage_station_id=series.get("provider_station_id", ""),
                    coverage_units=series.get("units", ""),
                    coverage_datum=series.get("vertical_datum", ""),
                    **source_evidence(
                        source_root, by_source.get((event, source_id), {}), provider, code
                    ),
                )
                rows.append(row)
                by_code[code].append(row)
    for code_rows in by_code.values():
        parsed = [r for r in code_rows if r["header_name"]]
        if len({r["provider"] for r in code_rows}) > 1:
            for row in code_rows:
                row["flags"].add("same_code_multiple_providers_not_crosswalked")
        for field in ("station_id", "name", "latitude", "longitude", "sensor", "units", "datum"):
            values = {str(r[f"header_{field}"]).casefold() for r in parsed}
            if len(values - UNKNOWN) > 1:
                for row in code_rows:
                    row["flags"].add(f"same_code_{field}_varies")
            if values - UNKNOWN and values & UNKNOWN:
                for row in code_rows:
                    row["flags"].add(f"mixed_{field}_availability")
    for row in rows:
        row["flags"] = ";".join(sorted(row["flags"]))
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True, help="Primary dataset checkout")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    pairs = recovery_pairs(ROOT / RECOVERY)
    if len(pairs) != 22 or len({p[0] for p in pairs}) != 7:
        raise ValueError("Unexpected development event/code scope in recovery.csv")
    manifest_bytes = (args.source_root / MANIFEST).read_bytes()
    manifest = json.loads(manifest_bytes)
    rows = audit(
        args.source_root.resolve(), pairs, manifest["series_coverage"], manifest["sources"]
    )
    manifest_sha = sha256(manifest_bytes).hexdigest()
    recovery_sha = sha256((ROOT / RECOVERY).read_bytes()).hexdigest()
    for row in rows:
        row.update(foundation_manifest_sha256=manifest_sha, recovery_sha256=recovery_sha)
    with args.output.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
