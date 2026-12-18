"""Audit descriptive observations for the frozen 41 missing-contour events, offline.

Report rows, event/site keys and source references have different denominators.
This audit neither verifies an arrival onset nor promotes a new site or event.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from hashlib import file_digest, sha256
from io import StringIO
from itertools import pairwise
from math import ceil, isclose, isfinite
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
APP = Path("app/demo-public/data")
FROZEN = Path("artifacts/eda/story/contour-coverage/2026-12-16__1704__contour-coverage__84125d5")
FROZEN_HASH = {
    "coverage.csv": "1de5168133799cd86134355648422c6af07f1c75ba957f3a73023b361a3336ea",
    "recovery.csv": "2aa6582ee4730d22a092953e51b0299245313ac70c833a53cd0bb93bbc9e41ce",
}
OUTPUT = Path("artifacts/eda/story/pacific-coverage-v1")
SOURCE_MANIFEST = Path("data/processed/arrival-waveforms/foundation-v5/manifest.json")
COMPOUND_EVENTS = {"usp0007jcu", "usp000gs2d", "usp000h2g9", "usp000h5np"}
STATUS_COLUMNS = {
    "normalized_source_samples": "normalized_sources",
    "verified_header_evidence": "header_evidence",
    "retained_unparsed_source": "unparsed",
    "unavailable_provider_response": "provider_unavailable",
    "unavailable": "missing_download",
}
type Row = dict[str, str | float | int | bool | None]
type Record = dict[str, Any]


def utc(value: str) -> datetime:
    """Parse an explicitly UTC timestamp without inventing a time basis."""
    time = datetime.fromisoformat(value)
    if time.utcoffset() != timedelta(0):
        raise ValueError("Expected an explicit UTC offset")
    return time.astimezone(UTC)


def record_qc(
    rows: list[dict[str, str]],
    start: datetime,
    stop: datetime,
    cadence: int,
) -> Row:
    """Profile cadence and conservative display-bin support of one exported record."""
    if cadence <= 0 or start >= stop:
        raise ValueError("Invalid viewer interval or cadence")
    expected = ceil((stop - start).total_seconds() / cadence)
    timestamps: list[datetime] = []
    by_stamp: Counter[datetime] = Counter()
    finite_candidates: set[datetime] = set()
    outside = invalid = nonfinite = 0
    for row in rows:
        value = row["numeric_value"]
        numeric = row["value_state"] == "finite_numeric" and bool(value) and isfinite(float(value))
        nonfinite += int(not numeric)
        try:
            time = utc(row["timestamp_utc"])
        except ValueError:
            invalid += 1
            continue
        timestamps.append(time)
        if not start <= time < stop:
            outside += 1
            continue
        by_stamp[time] += 1
        if numeric:
            finite_candidates.add(time)
    observed = sorted(by_stamp)
    usable = sorted(time for time in finite_candidates if by_stamp[time] == 1)
    occupied = {int((time - start).total_seconds() // cadence) for time in observed}
    bins = sorted({int((time - start).total_seconds() // cadence) for time in usable})
    observed_deltas = [(b - a).total_seconds() for a, b in pairwise(observed)]
    usable_deltas = [(b - a).total_seconds() for a, b in pairwise(usable)]
    modes = Counter(observed_deltas)
    mode = min(modes, key=lambda delta: (-modes[delta], delta)) if modes else None
    longest = streak = 0
    previous = -2
    for index in bins:
        streak = streak + 1 if index == previous + 1 else 1
        longest = max(streak, longest)
        previous = index
    unsupported = max(b - a - 1 for a, b in pairwise([-1, *bins, expected]))
    return dict(
        expected_bins=expected,
        usable_bins=len(bins),
        empty_timestamp_bins=expected - len(occupied),
        missing_or_unusable_bins=expected - len(bins),
        coverage_fraction=len(bins) / expected,
        first_sample_utc=observed[0].isoformat() if observed else None,
        last_sample_utc=observed[-1].isoformat() if observed else None,
        max_timestamp_delta_seconds=max(observed_deltas, default=None),
        max_usable_delta_seconds=max(usable_deltas, default=None),
        timestamp_gap_steps=sum(delta > cadence for delta in observed_deltas),
        usable_gap_steps=sum(delta > cadence for delta in usable_deltas),
        modal_delta_seconds=mode,
        off_cadence_steps=sum(delta != cadence for delta in observed_deltas),
        longest_supported_minutes=longest * cadence / 60,
        longest_unsupported_minutes=unsupported * cadence / 60,
        duplicate_timestamp_rows=sum(n for n in by_stamp.values() if n > 1),
        duplicate_timestamp_excess=sum(n - 1 for n in by_stamp.values() if n > 1),
        out_of_order_steps=sum(a > b for a, b in pairwise(timestamps)),
        outside_window_rows=outside,
        invalid_timestamp_rows=invalid,
        blank_or_nonfinite_rows=nonfinite,
        viewer_support_pass=len(bins) / expected >= 0.8 and longest * cadence >= 3600,
    )


def checked_bytes(root: Path, relative: str, digest: str, size: int | None = None) -> bytes:
    """Read one explicitly scoped receipt and verify its expected bytes."""
    path = root / relative
    resolved = path.resolve()
    if not resolved.is_relative_to(root.resolve()) or resolved != root.resolve() / relative:
        raise ValueError(f"Unsafe or redirected receipt path: {relative}")
    payload = path.read_bytes()
    if sha256(payload).hexdigest() != digest or (size is not None and len(payload) != size):
        raise ValueError(f"Receipt mismatch: {relative}")
    return payload


def frozen_rows(root: Path, name: str) -> dict[str, dict[str, str]]:
    """Read exactly the frozen unique 41-event denominator."""
    raw = checked_bytes(root / FROZEN, name, FROZEN_HASH[name])
    rows = list(csv.DictReader(StringIO(raw.decode("utf-8"))))
    indexed = {row["event_id"]: row for row in rows}
    if len(rows) != 41 or len(indexed) != 41:
        raise ValueError(f"Expected 41 exact event IDs: {name}")
    return indexed


def report_counts(app_root: Path, event: Record) -> Row:
    """Recount timed report rows by named provider, not physical gauges."""
    event_id = event["event_id"]
    receipt = event["arrivals"]
    if receipt["path"] != f"story-arrivals-v2/{event_id}.json":
        raise ValueError(f"Unexpected reported-time receipt: {event_id}")
    payload: Record = json.loads(
        checked_bytes(app_root, receipt["path"], receipt["sha256"], receipt["bytes"])
    )
    if (payload["event_id"], payload["origin_time_utc"]) != (event_id, event["origin_time_utc"]):
        raise ValueError(f"Report identity mismatch: {event_id}")
    reports: list[Record] = payload["reports"]
    if len({r["report_id"] for r in reports}) != len(reports):
        raise ValueError(f"Duplicate report ID: {event_id}")
    counts: Row = {"arrivals_sha256": receipt["sha256"]}
    if any(r["source"] not in {"ntwc", "ncei"} for r in reports):
        raise ValueError(f"Unexpected app report source: {event_id}")
    for provider in ("ntwc", "ncei"):
        provider_reports = [r for r in reports if r["source"] == provider]
        timed = [r for r in provider_reports if r["reported_minutes"] is not None]
        sites = [r["site_id"] for r in timed if r["site_id"]]
        if len(timed) != event["counts"][f"{provider}_reported"]:
            raise ValueError(f"Reported count mismatch: {event_id}/{provider}")
        counts.update(
            {
                f"app_{provider}_report_rows": len(provider_reports),
                f"app_{provider}_reported": len(timed),
                f"app_{provider}_distinct_site_keys": len(set(sites)),
                f"app_{provider}_reported_without_site_key": len(timed) - len(sites),
                f"app_{provider}_reported_repeat_site_keys": len(sites) - len(set(sites)),
            }
        )
    return counts


def raw_receipt(root: Path, raw: Record) -> str:
    """Check one source-manifest receipt without resolving or following a URL."""
    relative = raw.get("raw_path")
    digest = raw.get("source_sha256")
    if not relative or not digest:
        return "no_expected_receipt"
    path = root / relative
    if not path.resolve().is_relative_to((root / "data/raw").resolve()):
        return "outside_raw_scope"
    try:
        with path.open("rb") as file:
            actual_hash = file_digest(file, "sha256").hexdigest()
        return "match" if actual_hash == digest else "sha_mismatch"
    except FileNotFoundError:
        return "not_found"


def served_ids(site: Record, sources: dict[str, Record], expected: list[str]) -> set[str]:
    """Older slices expose only their anchor; joined archives must pin the entire group."""
    anchor = site["source"]
    if "sources" not in site:
        return {anchor["source_id"]}
    members: list[Record] = site["sources"]
    if (
        site["product"] != "archive_window"
        or len(set(expected)) < 2
        or [m["source_id"] for m in members] != sorted(set(expected))
        or members[0] != anchor
        or any(sources[m["source_id"]]["source_sha256"] != m["sha256"] for m in members)
    ):
        raise ValueError("Archive provenance differs from the catalog group")
    return set(expected)


def inspect_bundle(
    app_root: Path,
    normalized_root: Path,
    event: Record,
    source_by_id: dict[str, Record],
    raw_status: dict[str, str],
    coverage_by_source: dict[str, Record],
) -> list[Row]:
    """Verify every exposed compressed series, then profile its actual samples."""
    pointer: Record | None = event["records"]
    if pointer is None:
        return []
    event_id = event["event_id"]
    bundle_id = f"records-{event_id}-v1"
    if pointer["bundle_id"] != bundle_id:
        raise ValueError(f"Unexpected record bundle: {event_id}")
    manifest: Record = json.loads(
        checked_bytes(
            app_root,
            f"{bundle_id}/manifest.json",
            pointer["manifest_sha256"],
            pointer["manifest_bytes"],
        )
    )
    if (
        manifest["event"]["event_id"] != event_id
        or manifest["event"]["origin_time_utc"] != event["origin_time_utc"]
    ):
        raise ValueError(f"Station bundle identity mismatch: {event_id}")
    assets = {asset["path"]: asset for asset in manifest["assets"]}
    start = utc(manifest["window"]["start_utc"])
    stop = utc(manifest["window"]["end_utc_exclusive"])
    origin = utc(event["origin_time_utc"])
    if start != origin - timedelta(hours=6) or stop != origin + timedelta(hours=30):
        raise ValueError(f"Unexpected viewer window: {event_id}")
    rows: list[Row] = []
    keys: set[str] = set()
    for site in manifest["stations"]:
        key: str = site["display_station_key"]
        if key in keys:
            raise ValueError(f"Repeated event/site key: {event_id}/{key}")
        keys.add(key)
        relative = f"stations/{site['station_id']}.csv.gz"
        asset = assets[relative]
        payload = checked_bytes(
            app_root, f"{bundle_id}/{relative}", asset["sha256"], asset["bytes"]
        )
        actual = list(csv.DictReader(StringIO(gzip.decompress(payload).decode("utf-8"))))
        source_id = site["source"]["source_id"]
        source = source_by_id[source_id]
        grouped = coverage_by_source[source_id]
        allowed = served_ids(site, source_by_id, grouped["source_ids"])
        if source["event_id"] != event_id or source["source_sha256"] != site["source"]["sha256"]:
            raise ValueError(f"Station source identity mismatch: {event_id}/{key}")
        if len(actual) != site["rows"] or any(
            sample["source_id"] not in allowed
            or (
                sample["event_id"],
                sample["station_key"],
                sample["units"],
                sample["vertical_datum"],
            )
            != (event_id, source["station_key"], site["units"], site["vertical_datum"])
            for sample in actual
        ):
            raise ValueError(f"Station asset schema/identity mismatch: {event_id}/{key}")
        cadence = int(source["declared_cadence_seconds"])
        qc = record_qc(actual, start, stop, cadence)
        quality_fields = ("coverage_fraction", "longest_supported_minutes")
        metrics_match = all(
            isclose(float(str(qc[field])), float(site[field]), rel_tol=0, abs_tol=1e-9)
            for field in quality_fields
        )
        grouped_match = all(
            isclose(float(grouped[field]), float(site[field]), rel_tol=0, abs_tol=1e-9)
            for field in quality_fields
        )
        group_size = len(grouped["source_ids"])
        # Recompute full support independently for both old and reconstructed slices.
        pooled = qc
        if group_size > 1:
            combined: list[dict[str, str]] = []
            for member in grouped["source_ids"]:
                part = source_by_id[member]
                for field in (
                    "event_id",
                    "provider_station_id",
                    "vertical_datum",
                    "units",
                    "provider",
                    "sensor",
                    "declared_cadence_seconds",
                ):
                    if part[field] != source[field]:
                        raise ValueError(f"Mixed {field} in coverage group: {key}")
                raw = checked_bytes(normalized_root, part["output_path"], part["output_sha256"])
                combined.extend(csv.DictReader(StringIO(gzip.decompress(raw).decode())))
            pooled = record_qc(combined, start, stop, cadence)
        rows.append(
            dict(
                event_id=event_id,
                display_station_key=key,
                station_id=site["station_id"],
                provider=source["provider"],
                datum=site["vertical_datum"],
                units=site["units"],
                product=site["product"],
                source_id=source_id,
                source_sha256=source["source_sha256"],
                raw_receipt=raw_status[source_id],
                asset_sha256=asset["sha256"],
                manifest_sha256=pointer["manifest_sha256"],
                asset_path=f"{bundle_id}/{relative}",
                rows=len(actual),
                declared_cadence_seconds=cadence,
                window_start_utc=start.isoformat(),
                window_end_utc_exclusive=stop.isoformat(),
                source_flagged_duplicate_rows=sum(
                    r["duplicate_timestamp"] == "True" for r in actual
                ),
                rows_with_provider_qc=sum(r["qc_state"] == "provided" for r in actual),
                app_coverage_fraction=site["coverage_fraction"],
                app_longest_supported_minutes=site["longest_supported_minutes"],
                catalog_group_source_count=group_size,
                catalog_group_source_ids=";".join(grouped["source_ids"]),
                app_metrics_match_catalog_group=grouped_match,
                pooled_coverage_fraction=pooled["coverage_fraction"],
                pooled_longest_supported_minutes=pooled["longest_supported_minutes"],
                coverage_metadata_scope="catalog_group" if group_size > 1 else "single_source",
                app_metrics_match=metrics_match,
                **qc,
            )
        )
    if len(rows) != manifest["accounting"]["station_count"]:
        raise ValueError(f"Station accounting mismatch: {event_id}")
    return rows


def audit(root: Path, source_root: Path, output: Path) -> None:
    """Reconcile all public development rows before writing the two audit tables."""
    coverage = frozen_rows(root, "coverage.csv")
    recovery = frozen_rows(root, "recovery.csv")
    app_root = root / APP
    app: list[Record] = json.loads((app_root / "events.json").read_bytes())["events"]
    events = {row["event_id"]: row for row in app if row["layers"] is None}
    if len(app) != 49 or events.keys() != coverage.keys() or coverage.keys() != recovery.keys():
        raise ValueError("App and both frozen 41-event denominators do not match")
    if {
        event_id
        for event_id, c in coverage.items()
        if c["component_scope"] == "compound_unresolved"
    } != COMPOUND_EVENTS:
        raise ValueError("Frozen compound-event identities changed")
    if not recovery["usb000sk6k"]["map_ocr_unverified"].startswith("9/10/2014"):
        raise ValueError("Frozen East Pacific Rise printed-date spelling changed")

    source_manifest_bytes = (source_root / SOURCE_MANIFEST).read_bytes()
    source_manifest_digest = sha256(source_manifest_bytes).hexdigest()
    manifest: Record = json.loads(source_manifest_bytes)
    sources: dict[str, list[Record]] = defaultdict(list)
    source_ids: dict[str, Record] = {}
    raw_status: dict[str, str] = {}
    for source in manifest["sources"]:
        event_id = source.get("event_id")
        if event_id not in coverage or source.get("purpose") not in {
            "event_window",
            "header_evidence",
        }:
            continue
        source_id = source["source_id"]
        if source_id in source_ids:
            raise ValueError(f"Duplicate recovery source ID: {source_id}")
        source_ids[source_id] = source
        sources[event_id].append(source)
        raw_status[source_id] = raw_receipt(source_root, source)
    eligible_sites: dict[str, set[str]] = defaultdict(set)
    coverage_by_source: dict[str, Record] = {}
    for series in manifest["series_coverage"]:
        if series.get("event_id") in coverage and series.get("display_eligible") is True:
            eligible_sites[series["event_id"]].add(series["display_station_key"])
            for source_id in series["source_ids"]:
                if source_id in coverage_by_source:
                    raise ValueError(f"Repeated source in eligible coverage groups: {source_id}")
                coverage_by_source[source_id] = series

    observations: list[Row] = []
    record_rows: list[Row] = []
    for event_id, old in coverage.items():
        event, previous = events[event_id], recovery[event_id]
        if not (
            event["origin_time_utc"] == old["origin_utc"] == previous["origin_utc"]
            and event["label"] == old["label"] == previous["label"]
        ):
            raise ValueError(f"Event label or origin disagreement: {event_id}")
        reports = report_counts(app_root, event)
        records = inspect_bundle(
            app_root,
            (source_root / SOURCE_MANIFEST).parent,
            event,
            source_ids,
            raw_status,
            coverage_by_source,
        )
        if (
            int(old["ntwc_reported"]) != reports["app_ntwc_reported"]
            or int(old["ncei_reported"]) != reports["app_ncei_reported"]
        ):
            raise ValueError(f"Frozen report-count disagreement: {event_id}")
        if not (
            len(records)
            == event["counts"]["stations"]
            == int(old["station_count"])
            == int(previous["app_stations"])
        ):
            raise ValueError(f"Frozen app-station count disagreement: {event_id}")
        current_sites = eligible_sites[event_id]
        if len(current_sites) != int(previous["display_eligible_sites"]) or not {
            row["display_station_key"] for row in records
        }.issubset(current_sites):
            raise ValueError(f"Existing-rule candidate-site disagreement: {event_id}")

        related = sources[event_id]
        dispositions = Counter(STATUS_COLUMNS[r["processing_status"]] for r in related)
        if len(related) != int(previous["prior_source_ids"]) or any(
            dispositions[column] != int(previous[column]) for column in STATUS_COLUMNS.values()
        ):
            raise ValueError(f"Frozen raw source classifications changed: {event_id}")
        checks = Counter(raw_status[r["source_id"]] for r in related)
        unparsed = [r for r in related if r["processing_status"] == "retained_unparsed_source"]
        codes = list(filter(None, previous["other_series_codes_not_verified_sites"].split(";")))
        record_rows.extend(records)
        observations.append(
            dict(
                event_id=event_id,
                origin_utc=old["origin_utc"],
                label=old["label"],
                component_event_ids=old["component_event_ids"],
                component_scope=old["component_scope"],
                source_page_date=old["source_page_date"],
                map_ocr_unverified=previous["map_ocr_unverified"],
                printed_date_status="date_order_unresolved"
                if event_id == "usb000sk6k"
                else "not_adjudicated",
                **reports,
                app_record_sites=len(records),
                existing_rule_eligible_sites=len(current_sites),
                existing_rule_eligible_site_keys=";".join(sorted(current_sites)),
                existing_three_site_threshold_met=len(current_sites) >= 3,
                other_series_codes_count=len(codes),
                other_series_codes_not_verified_sites=";".join(codes),
                prior_source_ids=len(related),
                frozen_local_sha_matches=int(previous["local_sha_matches"]),
                raw_sha_matches=checks["match"],
                raw_sha_mismatch=checks["sha_mismatch"],
                raw_not_found=checks["not_found"],
                raw_no_expected_receipt=checks["no_expected_receipt"],
                raw_outside_scope=checks["outside_raw_scope"],
                raw_sha_count_matches_frozen=checks["match"] == int(previous["local_sha_matches"]),
                **{column: dispositions[column] for column in STATUS_COLUMNS.values()},
                unparsed_sha_matches=sum(raw_status[r["source_id"]] == "match" for r in unparsed),
                unparsed_format_families=json.dumps(
                    Counter(r["unsupported_format_family"] for r in unparsed), sort_keys=True
                ),
                unparsed_parse_reasons=json.dumps(
                    Counter(r["parse_reason"] for r in unparsed), sort_keys=True
                ),
                unavailable_reasons=json.dumps(
                    Counter(
                        r.get("provider_error", {}).get("error", {}).get("message", r["reason"])
                        for r in related
                        if r["processing_status"]
                        in {
                            "unavailable",
                            "unavailable_provider_response",
                        }
                    ),
                    sort_keys=True,
                ),
                app_record_window_qc_pass=sum(
                    row["viewer_support_pass"] is True for row in records
                ),
                app_record_metrics_match=sum(row["app_metrics_match"] is True for row in records),
                app_record_any_missing_or_unusable=sum(
                    bool(row["missing_or_unusable_bins"]) for row in records
                ),
                app_record_any_duplicate_timestamp=sum(
                    bool(row["duplicate_timestamp_rows"]) for row in records
                ),
                app_record_datums=";".join(sorted({str(row["datum"]) for row in records})),
                source_manifest_sha256=source_manifest_digest,
                suggested_check=previous["suggested_check"],
                observation_limits=(
                    "provider report rows and site keys are not deduplicated physical sites; "
                    "datum not pooled"
                ),
                disposition="descriptive_only_no_new_admission_or_arrival_pick",
            )
        )
    if len(source_ids) != 542 or sum(int(str(row["unparsed"])) for row in observations) != 18:
        raise ValueError("Frozen 542-source or 18-unparsed denominator changed")
    output.mkdir(parents=True, exist_ok=True)
    for name, rows in (("observations.csv", observations), ("record-qc.csv", record_rows)):
        with (output / name).open("x", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


def main() -> None:
    """Screen the frozen public development observations with no network access."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=ROOT / OUTPUT)
    args = parser.parse_args()
    audit(ROOT, args.source_root, args.output_dir)
    print(f"Wrote observation and record QC tables → {args.output_dir}")


if __name__ == "__main__":
    main()
