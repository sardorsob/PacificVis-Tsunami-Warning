"""Compare seven archived NOS series with exact-clock CO-OPS alternatives."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from io import StringIO
from math import isclose, isfinite
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts.story.screen_pacific_observations import (  # noqa: E402
    SOURCE_MANIFEST,
    Record,
    Row,
    checked_bytes,
    record_qc,
    utc,
)

RECORD_QC = Path("artifacts/eda/story/pacific-coverage-v1/record-qc.csv")
QC_SHA256 = "fc19d7c30784658be3cbc9e855b73610c3d15f74b0f5b9ea922886278ce1e554"
SOURCE_MANIFEST_SHA256 = "2fe367fb7de7f23b758bc65477c55d739626e62699fc0fb7fdc74285831868d1"
RECEIPTS = Path("artifacts/eda/story/pacific-observations-v1/seven-receipts.csv")
RAW = Path("data/raw/pacific-observations-v1")
APP = Path("app/demo-public/data")
CADENCE = {"one_minute_water_level": 60, "water_level": 360}


@dataclass(frozen=True)
class SeriesQC:
    """Unambiguous native timestamps, numeric support and uninterpreted flags."""

    values: dict[datetime, float]
    qc: Row
    provider_flags: dict[str, int]
    state: str
    metadata: dict[str, str]


def profile(
    rows: list[dict[str, str]],
    start: datetime,
    stop: datetime,
    cadence: int,
) -> SeriesQC:
    """Separate display-bin coverage from finite unique exact-clock values."""
    counts: Counter[datetime] = Counter()
    flags: Counter[str] = Counter()
    finite: dict[datetime, float] = {}
    for row in rows:
        try:
            timestamp = utc(row["timestamp_utc"])
        except ValueError:
            continue
        if not start <= timestamp < stop:
            continue
        counts[timestamp] += 1
        if row["qc_state"] == "provided":
            flags[row["qc_json"]] += 1
        if row["value_state"] == "finite_numeric":
            finite[timestamp] = float(row["numeric_value"])
    numeric = {time: value for time, value in finite.items() if counts[time] == 1}
    qc = record_qc(rows, start, stop, cadence)
    qc["rows_with_provider_flags_in_window"] = sum(flags.values())
    return SeriesQC(numeric, qc, dict(flags), "numeric" if numeric else "no_numeric", {})


def parse_coops(
    payload: bytes,
    station_id: str,
    start: datetime,
    stop: datetime,
    product: str,
) -> SeriesQC:
    """Decode standard CO-OPS GMT JSON; caller verifies metric datum/request identity."""
    cadence = CADENCE[product]
    body: Record = json.loads(payload)
    if "error" in body:
        qc = profile([], start, stop, cadence).qc
        return SeriesQC({}, qc, {}, "provider_error", {"message": str(body["error"]["message"])})
    metadata: Record = body["metadata"]
    if str(metadata["id"]) != station_id:
        raise ValueError(f"Alternate station metadata does not match {station_id}")
    native: list[Record] = body["data"]
    rows: list[dict[str, str]] = []
    for item in native:
        stamp = str(item.get("t", ""))
        try:
            if len(stamp) < 16:
                raise ValueError("No minute clock")
            time = datetime.fromisoformat(stamp)
            if time.tzinfo is None:
                time = time.replace(tzinfo=UTC)
            stamp = utc(time.isoformat()).isoformat()
        except ValueError:
            stamp = ""
        value = str(item.get("v", ""))
        try:
            usable = isfinite(float(value))
        except ValueError:
            usable = False
        flags = {key: str(item[key]) for key in ("f", "q") if item.get(key) not in (None, "")}
        rows.append(
            dict(
                timestamp_utc=stamp,
                numeric_value=value if usable else "",
                value_state="finite_numeric" if usable else "unusable",
                qc_state="provided" if flags else "not_provided",
                qc_json=json.dumps(flags, sort_keys=True, separators=(",", ":")),
            )
        )
    result = profile(rows, start, stop, cadence)
    return SeriesQC(
        result.values,
        result.qc,
        result.provider_flags,
        result.state,
        {key: str(metadata.get(key, "")) for key in ("id", "name", "lat", "lon")},
    )


def compare_exact(reference: SeriesQC, alternate: SeriesQC) -> Row:
    """Describe offsets at exact shared UTC timestamps, with no adjustments."""
    shared = sorted(reference.values.keys() & alternate.values.keys())
    result: Row = dict(
        exact_overlap_count=len(shared),
        median_alternate_minus_reference_m=None,
        p10_alternate_minus_reference_m=None,
        p90_alternate_minus_reference_m=None,
        p90_minus_p10_offset_m=None,
    )
    if shared:
        offsets = np.array([alternate.values[time] - reference.values[time] for time in shared])
        p10, median, p90 = np.quantile(offsets, [0.1, 0.5, 0.9])
        result.update(
            median_alternate_minus_reference_m=float(median),
            p10_alternate_minus_reference_m=float(p10),
            p90_alternate_minus_reference_m=float(p90),
            p90_minus_p10_offset_m=float(p90 - p10),
        )
    return result


def csv_rows(payload: bytes) -> list[dict[str, str]]:
    """Decode a UTF-8 CSV receipt."""
    return list(csv.DictReader(StringIO(payload.decode("utf-8"))))


def load_archive(
    root: Path,
    source_root: Path,
    target: dict[str, str],
    sources: dict[str, Record],
    groups: list[Record],
    event: Record,
) -> tuple[SeriesQC, SeriesQC, list[Record], datetime, datetime]:
    """Reverify the app asset and both NOS raw and normalized receipt slices."""
    event_id, station = target["event_id"], target["station_id"]
    ids = target["catalog_group_source_ids"].split(";")
    group = [
        item
        for item in groups
        if (item["event_id"], item["display_station_key"], item["source_ids"])
        == (event_id, target["display_station_key"], ids)
    ]
    if len(group) != 1 or len(set(ids)) != 2 or target["source_id"] not in ids:
        raise ValueError(f"Expected one pinned two-slice coverage group: {event_id}/{station}")
    records = [sources[source_id] for source_id in ids]
    served_source = sources[target["source_id"]]
    if served_source["source_sha256"] != target["source_sha256"]:
        raise ValueError(f"Served source hash mismatch: {event_id}/{station}")
    pooled_rows: list[dict[str, str]] = []
    for part in records:
        if (
            tuple(
                part[field]
                for field in (
                    "event_id",
                    "provider_station_id",
                    "provider",
                    "units",
                    "vertical_datum",
                    "declared_cadence_seconds",
                    "purpose",
                    "sensor",
                )
            )
            != (event_id, station, "NOS", "m", "MLLW", 60, "event_window", served_source["sensor"])
            or not (
                Path(part["raw_path"]).is_relative_to("data/raw/ia/windows-v1")
                or Path(part["raw_path"]).is_relative_to(f"data/raw/ia/site-headers-v2/{event_id}")
            )
            or part["output_path"] != f"{event_id}/{part['source_id']}.csv.gz"
        ):
            raise ValueError(f"Unexpected archive slice identity: {event_id}/{station}")
        checked_bytes(source_root, part["raw_path"], part["source_sha256"], part["source_bytes"])
        payload = checked_bytes(
            source_root / SOURCE_MANIFEST.parent,
            part["output_path"],
            part["output_sha256"],
        )
        pooled_rows.extend(csv_rows(gzip.decompress(payload)))
    pointer = event["records"]
    bundle = f"records-{event_id}-v1"
    if (pointer["bundle_id"], pointer["manifest_sha256"]) != (bundle, target["manifest_sha256"]):
        raise ValueError(f"Unexpected app bundle: {event_id}")
    manifest: Record = json.loads(
        checked_bytes(
            root / APP,
            f"{bundle}/manifest.json",
            pointer["manifest_sha256"],
            pointer["manifest_bytes"],
        )
    )
    asset_name = f"stations/{station}.csv.gz"
    assets = [item for item in manifest["assets"] if item["path"] == asset_name]
    sites = [item for item in manifest["stations"] if item["station_id"] == station]
    if (
        (manifest["event"]["event_id"], manifest["event"]["origin_time_utc"])
        != (event_id, event["origin_time_utc"])
        or len(assets) != 1
        or len(sites) != 1
        or assets[0]["sha256"] != target["asset_sha256"]
        or sites[0]["source"]["source_id"] != target["source_id"]
        or sites[0]["source"]["sha256"] != target["source_sha256"]
        or target["asset_path"] != f"{bundle}/{asset_name}"
    ):
        raise ValueError(f"Unexpected app asset: {event_id}/{station}")
    served_rows = csv_rows(
        gzip.decompress(
            checked_bytes(
                root / APP,
                target["asset_path"],
                assets[0]["sha256"],
                assets[0]["bytes"],
            )
        )
    )
    start = utc(manifest["window"]["start_utc"])
    stop = utc(manifest["window"]["end_utc_exclusive"])
    origin = utc(event["origin_time_utc"])
    if (start, stop) != (origin - timedelta(hours=6), origin + timedelta(hours=30)) or (
        start,
        stop,
    ) != (utc(target["window_start_utc"]), utc(target["window_end_utc_exclusive"])):
        raise ValueError(f"Unexpected archive window: {event_id}")
    served = profile(served_rows, start, stop, 60)
    pooled = profile(pooled_rows, start, stop, 60)
    for current, old in ((served, ""), (pooled, "pooled_")):
        for field in ("coverage_fraction", "longest_supported_minutes"):
            if not isclose(float(str(current.qc[field])), float(target[old + field]), abs_tol=1e-9):
                raise ValueError(f"Archive support does not replay: {event_id}/{station}/{field}")
    return served, pooled, records, start, stop


def verify_receipt(
    row: dict[str, str], relative: Path, start: datetime, stop: datetime, datum: str = "MLLW"
) -> int:
    """Require exact product/station and declared GMT metric datum request."""
    url = urlsplit(row["url"])
    query = parse_qs(url.query)
    if (
        (url.scheme, url.netloc, url.path)
        != ("https", "api.tidesandcurrents.noaa.gov", "/api/prod/datagetter")
        or any(
            query.get(key) != [value]
            for key, value in (
                ("station", row["station_id"]),
                ("product", row["product"]),
                ("time_zone", "gmt"),
                ("datum", datum),
                ("units", "metric"),
                ("format", "json"),
                ("begin_date", start.strftime("%Y%m%d %H:%M")),
                ("end_date", stop.strftime("%Y%m%d %H:%M")),
            )
        )
        or (row["path"] and row["path"] != str(relative))
    ):
        raise ValueError(f"Unexpected CO-OPS receipt identity: {relative}")
    utc(row["checked_utc"])
    return int(row["http_status"])


def run(root: Path, source_root: Path, output: Path, station_datum: bool = False) -> None:
    """Export only the frozen seven pairs and two explicitly scoped products."""
    if output.exists():
        raise ValueError(f"--output must be new: {output}")
    targets = [
        row
        for row in csv_rows(checked_bytes(root, str(RECORD_QC), QC_SHA256))
        if row["app_metrics_match"] == "False"
    ]
    expected = {(t["event_id"], t["station_id"], p) for t in targets for p in CADENCE}
    datum = "STND" if station_datum else "MLLW"
    receipts = RECEIPTS.with_name("datum-receipts.csv") if station_datum else RECEIPTS
    received = csv_rows((root / receipts).read_bytes())
    indexed = {(r["event_id"], r["station_id"], r["product"]): r for r in received}
    if (
        len(targets) != 7
        or len(expected) != 14
        or len(received) != 14
        or indexed.keys() != expected
    ):
        raise ValueError(
            "Expected exactly the seven mismatch pairs, each with two product receipts"
        )
    catalog: Record = json.loads(
        checked_bytes(
            source_root,
            str(SOURCE_MANIFEST),
            SOURCE_MANIFEST_SHA256,
        )
    )
    source_ids = {
        sid for target in targets for sid in target["catalog_group_source_ids"].split(";")
    }
    sources = {
        item["source_id"]: item for item in catalog["sources"] if item["source_id"] in source_ids
    }
    events = {
        event["event_id"]: event
        for event in json.loads((root / APP / "events.json").read_bytes())["events"]
    }
    rows: list[Row] = []
    for target in targets:
        event_id, station = target["event_id"], target["station_id"]
        served, pooled, records, start, stop = load_archive(
            root,
            source_root,
            target,
            sources,
            catalog["series_coverage"],
            events[event_id],
        )
        for product, cadence in CADENCE.items():
            receipt = indexed[event_id, station, product]
            suffix = "-STND" if station_datum else ""
            relative = RAW / event_id / station / f"{product}{suffix}.json"
            status = verify_receipt(receipt, relative, start, stop, datum)
            payload = None
            if receipt["path"] or receipt["sha256"]:
                payload = checked_bytes(root, str(relative), receipt["sha256"])
            if status == 200:
                if payload is None:
                    raise ValueError(f"Missing successful response snapshot: {relative}")
                alternate = parse_coops(payload, station, start, stop, product)
            else:
                alternate = SeriesQC({}, {}, {}, "http_unavailable", {})
            row: Row = dict(
                event_id=event_id,
                station_id=station,
                product=product,
                http_status=status,
                request_url=receipt["url"],
                checked_utc=receipt["checked_utc"],
                alternate_path=receipt["path"],
                alternate_sha256=receipt["sha256"],
                window_start_utc=start.isoformat(),
                window_end_utc_exclusive=stop.isoformat(),
                archive_source_ids=target["catalog_group_source_ids"],
                archive_raw_hashes=";".join(part["source_sha256"] for part in records),
                archive_sensor=str(records[0]["sensor"]),
                archive_datum="MLLW",
                archive_units="m",
                alternate_datum_requested=datum,
                alternate_units_requested="m",
                alternate_sensor="not established by API metadata",
                alternate_state=alternate.state,
                alternate_expected_bins=int(36 * 3600 / cadence),
                alternate_station_metadata=json.dumps(alternate.metadata, sort_keys=True),
                archive_locations=json.dumps(
                    [
                        {key: part["source_metadata"].get(key) for key in ("latitude", "longitude")}
                        for part in records
                    ],
                    sort_keys=True,
                ),
                limitation=(
                    "Exact UTC overlap only; datum realization, instrument, location "
                    "and processing equivalence unverified. No adjustment."
                ),
            )
            for name, series in (("served", served), ("pooled", pooled), ("alternate", alternate)):
                usable_qc = series.qc if series.state != "provider_error" else {}
                row.update({f"{name}_{key}": value for key, value in usable_qc.items()})
                row[f"{name}_provider_flags"] = json.dumps(series.provider_flags, sort_keys=True)
            for name, reference in (("served", served), ("pooled", pooled)):
                row.update(
                    {
                        f"{name}_vs_alternate_{key}": value
                        for key, value in compare_exact(reference, alternate).items()
                    }
                )
            rows.append(row)
    output.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with output.open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    """Audit pinned local responses without requesting new data."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--station-datum", action="store_true")
    args = parser.parse_args()
    run(ROOT, args.source_root, args.output, args.station_datum)


if __name__ == "__main__":
    main()
