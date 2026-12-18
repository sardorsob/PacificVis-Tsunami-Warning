"""Audit candidate records without changing release permissions or source clocks."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from math import isfinite
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from scripts.story.audit_pacific_alternates import csv_rows, verify_receipt
from scripts.story.check_coastal_history import date_evidence, metadata
from scripts.story.inspect_archived_clocks import inspect as inspect_clocks
from scripts.story.resolve_dart_windows import parse_capture, summarize_window

type Row = dict[str, Any]
type TextRow = dict[str, str]
type Pair = tuple[str, str]

ROOT = Path.cwd()
STORY = Path("artifacts/eda/story")
EVIDENCE = STORY / "pacific-evidence-v1"
OBSERVATIONS = STORY / "pacific-observations-v1"
BLOCKERS = STORY / "pacific-coverage-v1/blockers.csv"
CADENCE = timedelta(minutes=6)
MIN_COVERAGE = 0.8
MIN_RUN = timedelta(hours=1)
MIN_SITES = 3
CHINIAK = "us2000cmy3"
NEW_RAW = Path("data/raw/animation-recovery-v1/coastal")
COOPS_URL = "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"
MDAPI_URL = "https://api.tidesandcurrents.noaa.gov/mdapi/prod/webapi/stations/"
NTWC_CHINIAK = "https://www.tsunami.gov/previous.events/?p=1-23-2018_Kodiak"
CHINIAK_RECEIPTS = {
    "9457292": (
        "ddc2abba32855e308b5f762200c3aeea366716412544e266f500fd7eda4a754d",
        "cf32a7e06502775cf4de39a025b90ce783339adc9de37d570480cca3d648d778",
    ),
    "9457527": (
        "500bdf8b7540e3b178fa94711e95e7bd7633578dac4778da5faed9dc45cbfb0f",
        "d84d13864e9598cd4a4212199cccb3468f5b5230c9d47cc9e0b2e18a5081fca7",
    ),
}


def read_rows(path: Path) -> list[TextRow]:
    """Read a versioned CSV input."""
    return csv_rows((ROOT / path).read_bytes())


def checked(path: Path, digest: str) -> bytes:
    """Read receipt bytes only from their expected location and SHA-256."""
    data = (ROOT / path).read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Changed source bytes: {path}")
    return data


def coastal_support(points: list[TextRow], start: datetime, stop: datetime) -> Row:
    """Score exact six-minute UTC ticks inside the unrounded half-open event window."""
    if (
        start.utcoffset() != timedelta(0)
        or stop.utcoffset() != timedelta(0)
        or stop - start != timedelta(hours=36)
    ):
        raise ValueError("Expected a 36-hour UTC window")
    first = start.replace(minute=start.minute - start.minute % 6, second=0, microsecond=0)
    if first < start:
        first += CADENCE
    expected = 360
    grouped: dict[datetime, list[TextRow]] = defaultdict(list)
    rejected: Counter[str] = Counter()
    for point in points:
        try:
            stamp = datetime.strptime(point.get("t", ""), "%Y-%m-%d %H:%M").replace(tzinfo=UTC)
        except ValueError:
            rejected["invalid_clock"] += 1
            continue
        if not start <= stamp < stop:
            rejected["outside"] += 1
        elif stamp.minute % 6:
            rejected["off_grid"] += 1
        else:
            grouped[stamp].append(point)
    clear: set[datetime] = set()
    numeric = 0
    duplicates = 0
    for stamp, rows in grouped.items():
        if len(rows) != 1:
            duplicates += 1
            continue
        row = rows[0]
        try:
            finite = isfinite(float(row.get("v", "")))
        except ValueError:
            finite = False
        if finite:
            numeric += 1
            if row.get("q") == "v" and row.get("f") == "0,0,0,0":
                clear.add(stamp)
    run = longest = gap = longest_gap = 0
    for i in range(expected):
        if first + i * CADENCE in clear:
            run += 1
            gap = 0
        else:
            gap += 1
            run = 0
        longest = max(longest, run)
        longest_gap = max(longest_gap, gap)
    return dict(
        expected_slots=expected,
        finite_unique_slots=numeric,
        clear_verified_slots=len(clear),
        first_clear_utc=min(clear).isoformat() if clear else "unknown",
        last_clear_utc=max(clear).isoformat() if clear else "unknown",
        longest_clear_run_slots=longest,
        longest_missing_or_unusable_slots=longest_gap,
        duplicate_slots=duplicates,
        invalid_clock_rows=rejected["invalid_clock"],
        off_grid_rows=rejected["off_grid"],
        outside_rows=rejected["outside"],
        candidate_support=len(clear) / expected >= MIN_COVERAGE and longest * CADENCE >= MIN_RUN,
        entirely_clear=len(clear) == expected,
    )


def event_window(origin: str) -> tuple[datetime, datetime]:
    """Use the frozen event origin without rounding clock boundaries."""
    time = datetime.fromisoformat(origin)
    return time - timedelta(hours=6), time + timedelta(hours=30)


def pair_index(rows: list[TextRow]) -> dict[Pair, TextRow]:
    """Require unique event/station identity."""
    result = {(row["event_id"], row["station_id"]): row for row in rows}
    if len(result) != len(rows):
        raise ValueError("Duplicate coastal event–station pair")
    return result


def screen_station(receipt: TextRow, history: TextRow) -> Row:
    """Verify a captured response, and keep timing support separate from site identity."""
    station = receipt["station_id"]
    start, stop = event_window(history["origin_utc"])
    path = Path(receipt["path"])
    status = verify_receipt(receipt, path, start, stop)
    source_state = "http_error"
    source_note = ""
    points: list[TextRow] = []
    if receipt["sha256"]:
        payload = checked(path, receipt["sha256"])
        if status == 200:
            body = json.loads(payload)
            if "error" in body:
                source_note = str(body["error"]["message"])
                source_state = (
                    "provider_no_data" if "no data" in source_note.lower() else "provider_error"
                )
            elif str(body["metadata"]["id"]) == station:
                points = body["data"]
                source_state = "sample_response"
            else:
                raise ValueError(f"Response station ID mismatch: {path}")
    profile = coastal_support(points, start, stop)
    removed = history["mdapi_reported_removed_relative_to_event"] == "before_event"
    reference = history["stratum"] == "reference_only"
    if removed:
        disposition = "specific_coops_id_removed_before_event"
    elif reference:
        disposition = "fixed_reference_only"
    elif profile["candidate_support"]:
        disposition = "priority_review_historical_identity_and_datum"
    else:
        disposition = "insufficient_clear_support_for_candidate"
    return dict(
        event_id=receipt["event_id"],
        station_id=station,
        station_name=history["mdapi_station_name"] or "unknown",
        prior_stratum=history["stratum"],
        metadata_lon=history["mdapi_lon"] or "unknown",
        metadata_lat=history["mdapi_lat"] or "unknown",
        position_basis="modern_mdapi_not_event_era_position",
        position_crs="unknown_in_capture_no_usage",
        start_utc=start.isoformat(),
        stop_utc_exclusive=stop.isoformat(),
        unit="m",
        request_datum="MLLW",
        receipt_http_status=status,
        source_state=source_state,
        source_note=source_note or "none",
        source_url=receipt["url"],
        source_sha256=receipt["sha256"] or "unknown",
        source_path=receipt["path"] or "unknown",
        source_checked_utc=receipt["checked_utc"],
        qc_documentation="https://api.tidesandcurrents.noaa.gov/api/prod/responseHelp.html",
        identity_metadata_url=history["metadata_url"],
        identity_metadata_sha256=history["metadata_sha256"] or "unknown",
        identity_metadata_path=history["metadata_path"] or "unknown",
        identity_metadata_checked_utc=history["metadata_checked_utc"],
        reported_established=history.get("reported_established") or "unknown",
        reported_removed=history.get("reported_removed") or "unknown",
        reported_established_relation=history["mdapi_reported_established_relative_to_event"],
        reported_removed_relation=history["mdapi_reported_removed_relative_to_event"],
        modern_datum_accepted=history["datum_accepted"] or "unknown",
        modern_datum_accepted_relation=history["datum_accepted_relative_to_event"],
        modern_datum_epoch=history["datum_epoch"] or "unknown",
        historical_site_identity="unverified_no_report_assignment",
        historical_vertical_datum="unverified_no_level_adjustment",
        reuse_review="not_reviewed_for_replay",
        **profile,
        reviewable_non_reference=profile["candidate_support"] and not removed and not reference,
        display_disposition=disposition,
        allowed_for_replay=False,
    )


def additional_chiniak(origin: str) -> list[Row]:
    """Recheck distinct NOAA station candidates with their 2026-12-17 capture receipts."""
    start, stop = event_window(origin)
    checked_utc = "2026-12-17T23:04:50Z"
    rows: list[Row] = []
    for station, (digest, md_digest) in CHINIAK_RECEIPTS.items():
        source = NEW_RAW / f"{station}.json"
        mdapi = NEW_RAW / f"{station}-metadata.json"
        (metadata,) = json.loads(checked(mdapi, md_digest))["stations"]
        if metadata["id"] != station:
            raise ValueError(f"Metadata ID mismatch for {station}")
        details = metadata["details"]
        reference = metadata["datums"]
        accepted = datetime.strptime(reference["accepted"], "%b %d %Y").date()
        established = datetime.fromisoformat(details["established"]).date()
        removed = datetime.fromisoformat(details["removed"]).date() if details["removed"] else None
        origin_date = datetime.fromisoformat(origin).date()
        url = (
            COOPS_URL
            + "?"
            + urlencode(
                dict(
                    station=station,
                    begin_date=start.strftime("%Y%m%d %H:%M"),
                    end_date=stop.strftime("%Y%m%d %H:%M"),
                    time_zone="gmt",
                    units="metric",
                    format="json",
                    datum="MLLW",
                    product="water_level",
                    application="PacificResearch",
                )
            )
        )
        rows.append(
            screen_station(
                dict(
                    event_id=CHINIAK,
                    station_id=station,
                    product="water_level",
                    http_status="200",
                    sha256=digest,
                    url=url,
                    path=str(source),
                    checked_utc=checked_utc,
                ),
                dict(
                    origin_utc=origin,
                    stratum="supplemental_coops_inventory_lead",
                    mdapi_station_name=metadata["name"],
                    mdapi_lon=str(metadata["lng"]),
                    mdapi_lat=str(metadata["lat"]),
                    metadata_url=f"{MDAPI_URL}{station}.json?expand=details%2Cdatums",
                    metadata_sha256=md_digest,
                    metadata_path=str(mdapi),
                    metadata_checked_utc=checked_utc,
                    reported_established=details["established"],
                    reported_removed=details["removed"],
                    mdapi_reported_established_relative_to_event=(
                        "before_event" if established < origin_date else "not_before_event"
                    ),
                    mdapi_reported_removed_relative_to_event=(
                        "before_event"
                        if removed and removed < origin_date
                        else "not_reported_before_event"
                    ),
                    datum_accepted=accepted.isoformat(),
                    datum_accepted_relative_to_event=(
                        "after_event" if accepted > origin_date else "not_after_event"
                    ),
                    datum_epoch=reference["epoch"],
                ),
            )
        )
    return rows


def coastal(events: dict[str, TextRow]) -> tuple[list[Row], list[Row]]:
    """Recompute the exact-grid coastal screen for the no-record event set."""
    histories = pair_index(read_rows(EVIDENCE / "coastal-history.csv"))
    receipts = pair_index(
        [
            row
            for name in ("seven-receipts.csv", "expansion-receipts.csv")
            for row in read_rows(OBSERVATIONS / name)
            if row["product"] == "water_level"
        ]
    )
    if histories.keys() != receipts.keys():
        raise ValueError("CO-OPS roster/receipt mismatch")
    mdapi = {row["station_id"]: row for row in read_rows(EVIDENCE / "metadata-receipts.csv")}
    seen_metadata: dict[str, Row] = {}
    groups: dict[str, list[Row]] = defaultdict(list)
    for (event_id, station), history in sorted(histories.items()):
        if event_id in events and events[event_id]["displayed_records"] == "0":
            if history["origin_utc"] != events[event_id]["origin_utc"]:
                raise ValueError(f"CO-OPS event clock mismatch: {event_id}")
            md = mdapi[station]
            if history["metadata_sha256"] != md["sha256"]:
                raise ValueError(f"CO-OPS metadata ledger differs from receipt: {station}")
            if station not in seen_metadata:
                seen_metadata[station], _ = metadata(ROOT, md)
            if details := seen_metadata[station].get("details"):
                date_fields = date_evidence(
                    details, datetime.fromisoformat(history["origin_utc"]).date()
                )
                if (
                    date_fields["removed"]["relation"]
                    != history["mdapi_reported_removed_relative_to_event"]
                ):
                    raise ValueError(f"CO-OPS documented removal differs from ledger: {station}")
                history = {
                    **history,
                    "reported_established": date_fields.get("established", {}).get("raw", ""),
                    "reported_removed": date_fields["removed"]["raw"],
                }
            groups[event_id].append(screen_station(receipts[event_id, station], history))
    groups[CHINIAK].extend(additional_chiniak(events[CHINIAK]["origin_utc"]))
    results: list[Row] = []
    for event_id, event in events.items():
        if event["displayed_records"] != "0":
            continue
        records = groups[event_id]
        supported = [row for row in records if row["reviewable_non_reference"]]
        clear = [row for row in supported if row["entirely_clear"]]
        results.append(
            dict(
                event_id=event_id,
                label=event["label"],
                origin_utc=event["origin_utc"],
                captured_windows=len(records),
                non_reference_supported=len(supported),
                prior_registry_entirely_clear=sum(
                    row["prior_stratum"] == "registry_only" for row in clear
                ),
                non_reference_entirely_clear_ids=";".join(row["station_id"] for row in clear)
                or "none",
                non_reference_supported_ids=";".join(row["station_id"] for row in supported)
                or "none",
                meets_three_site_support_only=len(supported) >= MIN_SITES,
                meets_three_site_all_clear_only=len(clear) >= MIN_SITES,
                qualified_for_replay=0,
                meets_three_site_replay_gate=False,
                remaining_gate="station_identity_event_datum_source_rights_and_release_review",
                prior_blockers=event["blockers"],
                targeted_report_source=NTWC_CHINIAK if event_id == CHINIAK else "not_applicable",
            )
        )
    return [row for rows in groups.values() for row in rows], results


def offshore_totals(
    events: dict[str, TextRow], prior: list[TextRow], additional: list[TextRow]
) -> list[Row]:
    """Screen the combined event/file grid; never identify a buoy deployment by filename."""
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    seen: set[Pair] = set()
    strict = [row for row in prior if row["canonical_event_file_row"] == "True"]
    for rows, route in ((strict, "strict"), (additional, "additional")):
        for row in rows:
            event_id = row["event_id"]
            key = (event_id, row["station_year_filename"])
            if key in seen or event_id not in events:
                raise ValueError(f"Duplicate offshore window or unexpected event: {key}")
            seen.add(key)
            count = counts[event_id]
            count["examined"] += 1
            usable = int(row["usable_unambiguous_timestamps"] or "0")
            if not usable:
                continue
            count[route] += 1
            if usable > 1 and all(
                row[key_] and float(row[key_]) <= 900
                for key_ in ("usable_leading_s", "usable_trailing_s", "usable_max_interior_s")
            ):
                count["short_spacing"] += 1
            if route == "strict":
                if row["overlapping_event_ids"]:
                    count["overlapping"] += 1
                if int(row["event_file_candidate_count"]) > 1:
                    count["multiple_candidates"] += 1
    result: list[Row] = []
    for event_id, event in events.items():
        n = counts[event_id]
        result.append(
            dict(
                event_id=event_id,
                label=event["label"],
                origin_utc=event["origin_utc"],
                examined_event_file_windows=n["examined"],
                strict_numeric=n["strict"],
                additional_numeric=n["additional"],
                numeric_window_count=n["strict"] + n["additional"],
                numeric_at_most_900s_spacing_count=n["short_spacing"],
                strict_numeric_overlapping_count=n["overlapping"],
                strict_numeric_multiple_deployment_candidates_count=n["multiple_candidates"],
                further_gate="deployment_token_qc_cadence_units_reuse_and_event_attribution",
                replay_qualified=0,
            )
        )
    return result


def dart_46409(origin: str) -> Row:
    """Replay the receipted 46409 station-year bytes and retain the recorder-access hold."""
    filename = "46409t2018.txt.gz"
    (receipt,) = [
        row for row in read_rows(OBSERVATIONS / "dart-receipts.csv") if row["filename"] == filename
    ]
    cache = Path("data/raw/pacific-observations-v1/dart")
    status, detail, samples, extra_year = parse_capture(ROOT, cache, filename, receipt)
    if samples is None:
        raise ValueError(f"46409 replay failed: {status}: {detail}")
    start, stop = event_window(origin)
    summary = summarize_window(samples, start, stop)
    (row,) = [
        row
        for row in read_rows(EVIDENCE / "offshore.csv")
        if row["event_id"] == CHINIAK
        and row["station_year_filename"] == filename
        and row["canonical_event_file_row"] == "True"
    ]
    for key in ("raw_rows", "usable_unambiguous_timestamps", "mode_stats_json"):
        if str(summary[key]) != row[key]:
            raise ValueError(f"46409 replay changed prior telemetry measurement: {key}")
    archive_sha = "f25e27bbf18b2d650aeed4d513ea02d942ea1534f1b5c953a395e781fc751795"
    archive = checked(Path("data/raw/pacific-evidence-v1/46409.html"), archive_sha)
    if b"46409_20160704to20180605_qc.csv.gz" not in archive:
        raise ValueError("Expected 46409 recorder filename missing from frozen archive")
    return dict(
        event_id=CHINIAK,
        origin_utc=origin,
        window_start_utc=start.isoformat(),
        window_stop_utc_exclusive=stop.isoformat(),
        filename=filename,
        telemetry_url=receipt["url"],
        telemetry_sha256=receipt["sha256"],
        telemetry_path=receipt["path"],
        telemetry_checked_utc=receipt["checked_utc"],
        quantity="water_column_height_estimated_from_bottom_pressure",
        units="m",
        coordinate_basis="inventory_position_not_sample_verified",
        deployment_id=row["deployment_id"],
        inventory_lat_deg=row["historical_lat_deg"],
        inventory_lon_deg=row["historical_lon_deg"],
        inventory_start_date=row["inventory_start_date"],
        inventory_end_date=row["inventory_end_date"],
        inventory_sha256=row["inventory_sha256"],
        off_year_rows=sum(extra_year.values()),
        **summary,
        deployment_page="https://www.ngdc.noaa.gov/hazard/dart/deployments/46409/?deployment=46409_20160703to20180606",
        deployment_page_sha256=archive_sha,
        recorder_filename="46409_20160704to20180605_qc.csv.gz",
        recorder_status="not_captured_automated_thredds_path_disallowed_by_host",
        first_peak_source="https://nctr.pmel.noaa.gov/alaska20180123/",
        source_peak_note="about 10 minutes on PMEL USGS 09:31:42 UTC clock; not first arrival",
        replay_qualified=False,
    )


def archived_clocks(source_root: Path) -> list[Row]:
    """Recompute all 18 hypotheses; keep alternate clocks and heights unchanged."""
    results: list[Row] = []
    for row in inspect_clocks(source_root):
        tested = datetime.fromisoformat(str(row["hypothesis_first"]))
        midnight = datetime.fromisoformat(str(row["filename_day"])).replace(tzinfo=tested.tzinfo)
        note = (
            "dual UTC clocks agree with filename; header contradicts; approval required"
            if row.get("dual_clock_matches")
            else "candidate checks shared tides, not time convention, sensor or vertical reference"
        )
        results.append(
            {
                **row,
                "hypothesis_label_minus_filename_midnight_s": (tested - midnight).total_seconds(),
                "verification_interpretation": note,
                "clock_change_applied": False,
                "allowed_for_replay": False,
            }
        )
    return sorted(results, key=lambda row: (row["event_id"], row["filename"]))


def write(path: Path, rows: list[Row]) -> None:
    """Create a deterministic CSV without replacing an earlier run."""
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("x", encoding="utf-8", newline="") as stream:
        out = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        out.writeheader()
        out.writerows(
            [
                {
                    key: row.get(key) if row.get(key) not in (None, "") else "unknown"
                    for key in fields
                }
                for row in rows
            ]
        )


def main() -> None:
    """Write separate coastal, offshore and archived-clock evidence ledgers."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    events = {row["event_id"]: row for row in read_rows(BLOCKERS)}
    if len(events) != 41:
        raise ValueError("Expected the frozen 41-event coverage screen")
    stations, coast_events = coastal(events)
    strict_path = EVIDENCE / "offshore.csv"
    expanded_path = EVIDENCE / "additional.csv"
    strict_data = (ROOT / strict_path).read_bytes()
    expanded_data = (ROOT / expanded_path).read_bytes()
    offshore_events = offshore_totals(events, csv_rows(strict_data), csv_rows(expanded_data))
    provenance = dict(
        strict_ledger_path=str(strict_path),
        strict_ledger_sha256=sha256(strict_data).hexdigest(),
        additional_ledger_path=str(expanded_path),
        additional_ledger_sha256=sha256(expanded_data).hexdigest(),
    )
    for event in offshore_events:
        event.update(provenance)
    products = {
        "coastal-candidates.csv": stations,
        "coastal-events.csv": coast_events,
        "offshore-events.csv": offshore_events,
        "offshore-46409.csv": [dart_46409(events[CHINIAK]["origin_utc"])],
        "clock-candidates.csv": archived_clocks(args.source_root),
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    if any((args.output_dir / name).exists() for name in products):
        raise ValueError("Use a new output destination; this audit does not overwrite evidence")
    for name, rows in products.items():
        write(args.output_dir / name, rows)
        print(f"{name}: {len(rows)} rows")


if __name__ == "__main__":
    main()
