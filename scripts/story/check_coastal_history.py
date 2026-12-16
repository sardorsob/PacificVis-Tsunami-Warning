"""Trace coastal roster leads and receipts without inferring historical deployments."""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import defaultdict
from datetime import date, datetime
from io import StringIO
from math import asin, cos, radians, sin, sqrt
from pathlib import Path
from statistics import median
from typing import Any, cast
from urllib.parse import parse_qs, urlsplit

from scripts.story import expand_pacific_windows as coastal
from scripts.story.audit_pacific_alternates import parse_coops, verify_receipt
from scripts.story.screen_pacific_observations import APP, checked_bytes, raw_receipt, utc

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = Path("artifacts/eda/story/pacific-evidence-v1/coastal-history.csv")
RECEIPTS = OUTPUT.parent / "metadata-receipts.csv"
METADATA = Path("data/raw/pacific-evidence-v1/metadata")
PROVENANCE = Path("artifacts/provenance/paper-source-manifest-v5.csv")
NCEI_RAW = tuple(
    Path("data/raw/arrival-recovery") / name
    for name in (
        "ncei-development-v1",
        "ncei-sample-v1",
    )
)
CHINIAK = "us2000cmy3"
PAIR_COUNT, STATION_COUNT, LEAD_COUNT = 177, 52, 119
OBSERVATIONS_SHA = "a416610ad21f4135c1e556867b324cb6a802044441076f00491e0c3e20bbb9ab"
REGISTRY_SHA = "61b6c61409459bd188ed7af4a164127e8432e57174913003c44feb1d6642be7e"
RECEIPT_HASHES = {
    "roster.csv": "16229aa9bb954a4387d049377464527ecc7a7217481f809745af2ee38d73f834",
    "water-levels.csv": "f6e65b70ffb8b72651fb2af42e6b2fbff4e2a006a3904ec4c2d89d052f950721",
    "retry-STND.csv": "84a7ec8a02179395fb68bf1690aaad1752b2eabb173d1338fecc98740c004561",
    "alternates.csv": "348fdae856c488437d4412017dd48fcc6f8ab474c8e2e8a5da75648df903179e",
    "datum-check.csv": "23ea289509f6ca77b45ffd8838f2bfdf57b044fbb26741acb535a323aeba9ee1",
}
DATE_FIELDS = {
    "established",
    "establisheddate",
    "dateestablished",
    "commissioned",
    "commissioningdate",
    "commissiondate",
    "datecommissioned",
    "installdate",
    "installed",
    "dateinstalled",
    "installationdate",
    "removaldate",
    "removed",
    "removedate",
    "dateremoved",
    "decommissioned",
    "decommissiondate",
    "decommissioningdate",
    "datedecommissioned",
    "origyear",
}
type Record = dict[str, Any]
type Pair = tuple[str, str]
type Point = tuple[float, float]
type CSV = dict[str, str]


def obj(value: object) -> Record:
    """Treat missing optional metadata objects as empty, not invented values."""
    return cast(Record, value) if isinstance(value, dict) else {}


def json_text(value: object) -> str:
    """Encode retained multi-source evidence without collapsing aliases."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def points(obj_: Record) -> Point | None:
    """Read either explicit longitude/latitude or NOAA's documented abbreviations."""
    lon = obj_.get("longitude", obj_.get("lng", obj_.get("lon")))
    lat = obj_.get("latitude", obj_.get("lat"))
    if not isinstance(lon, (str, float, int)) or not isinstance(lat, (str, float, int)):
        return None
    try:
        x, y = float(lon), float(lat)
    except (TypeError, ValueError):
        return None
    return (
        (x, y)
        if not isinstance(lat, bool)
        and not isinstance(lon, bool)
        and (-180 <= x <= 180 and -90 <= y <= 90)
        else None
    )


def distance_km(a: Point | None, b: Point | None) -> float | None:
    """Use the same 6371 km sphere as the frozen coastal roster search."""
    if a is None or b is None:
        return None
    lon, lat = map(radians, a)
    x, y = map(radians, b)
    angular = sin((y - lat) / 2) ** 2 + cos(lat) * cos(y) * sin((x - lon) / 2) ** 2
    return 12742 * asin(sqrt(min(1, angular)))


def alias_candidates(place: Record, stations: list[Record]) -> tuple[list[Record], str | None]:
    """Trace every same-prefix alias and refuse multiple qualifying coordinates."""
    label = place["label"].split(",")[0].strip().upper()
    candidates: list[Record] = []
    for station in stations:
        if not label or station["name"].split(",")[0].strip().upper() != label:
            continue
        distance = distance_km(points(place), points(station))
        candidates.append(
            dict(
                station_id=station["id"],
                registry_name=station["name"],
                registry_distance_km=distance,
                within_1km=distance is not None and distance <= 1,
            )
        )
    near = [row["station_id"] for row in candidates if row["within_1km"]]
    return candidates, near[0] if len(near) == 1 else None


def date_evidence(details: Record, origin: date) -> dict[str, dict[str, str]]:
    """Compare provider-supplied calendar precision without claiming a deployment date."""
    found: dict[str, dict[str, str]] = {}
    for key, supplied in sorted(details.items()):
        if re.sub(r"[^a-z]", "", key.lower()) not in DATE_FIELDS:
            continue
        raw = str(supplied) if supplied is not None else ""
        value = raw.strip()
        if not value or value.lower() in ("none", "null", "unknown", "n/a", "na", "-"):
            relation = "not_supplied"
        else:
            relation = "unparsed_precision"
            for fmt, precision in (
                ("%Y-%m-%d", "day"),
                ("%Y-%m-%dT%H:%M:%SZ", "day"),
                ("%Y-%m-%d %H:%M:%S", "day"),
                ("%b %d %Y", "day"),
                ("%m/%d/%Y", "day"),
                ("%B %d, %Y", "day"),
                ("%Y-%m", "month"),
                ("%B %Y", "month"),
                ("%Y", "year"),
            ):
                try:
                    parsed = datetime.strptime(value, fmt).date()
                except ValueError:
                    continue
                match = (
                    origin
                    if precision == "day"
                    else origin.replace(day=1)
                    if precision == "month"
                    else origin.replace(month=1, day=1)
                )
                relation = (
                    "before_event"
                    if parsed < match
                    else "after_event"
                    if parsed > match
                    else f"same_calendar_{precision}"
                )
                break
        found[key] = {"raw": raw, "relation": relation}
    return found


def table(root: Path, relative: Path, digest: str | None = None) -> list[CSV]:
    """Read an optionally pinned CSV from the named local evidence root."""
    raw = checked_bytes(root, str(relative), digest) if digest else (root / relative).read_bytes()
    return list(csv.DictReader(StringIO(raw.decode("utf-8"))))


def metadata(root: Path, receipt: CSV) -> tuple[Record, str]:
    """Check one exact MDAPI request and independent station/details identifiers."""
    station = receipt["station_id"]
    url = urlsplit(receipt["url"])
    relative = str(METADATA / f"{station}.json")
    if (url.scheme, url.netloc, url.path) != (
        "https",
        "api.tidesandcurrents.noaa.gov",
        f"/mdapi/prod/webapi/stations/{station}.json",
    ) or parse_qs(url.query) != {"expand": ["details,datums"], "units": ["metric"]}:
        raise ValueError(f"Unexpected metadata request: {station}")
    utc(receipt["checked_utc"])
    if receipt["path"] not in ("", relative):
        raise ValueError(f"Unexpected metadata receipt path: {station}")
    payload = checked_bytes(root, relative, receipt["sha256"]) if receipt["path"] else None
    if receipt["http_status"] != "200":
        return {}, "http_failure"
    if payload is None:
        raise ValueError(f"Missing local successful receipt: {station}")
    response: Record = json.loads(payload)
    stations = response.get("stations", [])
    if response.get("count") != 1 or len(stations) != 1 or str(stations[0].get("id")) != station:
        raise ValueError(f"Expected one matching response station ID: {station}")
    current = obj(stations[0])
    details = obj(current.get("details"))
    if details.get("id") is not None and str(details["id"]) != station:
        raise ValueError(f"Expanded station details ID disagrees: {station}")
    return current, "verified_station_id"


def native_report(
    report: Record,
    items: list[Record],
    place: Record,
) -> Record:
    """Recover the native receipt item by verified source ordinal, not fuzzy labels."""
    prefix, _, ordinal = report["report_id"].rpartition(":")
    if prefix != report["source_id"] or not ordinal.isdigit() or not 0 < int(ordinal) <= len(items):
        raise ValueError(f"Unexpected NCEI report ordinal: {report['report_id']}")
    item = items[int(ordinal) - 1]
    raw_label = item["locationName"]
    if " ".join(raw_label.split()) != report["place_text"] or points(item) != points(place):
        raise ValueError(
            f"NCEI label/position disagrees with the raw ordinal: {report['report_id']}"
        )
    return dict(
        report_id=report["report_id"],
        source_id=report["source_id"],
        source_sha256=report["source_sha256"],
        native_report_id=item["id"],
        native_event_id=item["tsunamiEventId"],
        native_label=raw_label,
        measurement_type_id=item.get("typeMeasurementId"),
        flags=report["source_flags"],
    )


def collect_links(
    root: Path,
    source_root: Path,
    events: dict[str, CSV],
    registry: list[Record],
) -> tuple[dict[Pair, list[Record]], dict[str, list[Record]], dict[Pair, Record], list[Record]]:
    """Rebuild the exact registry joins and retain rejected same-label alternatives."""
    provenance = {row["source_id"]: row for row in table(root, PROVENANCE)}
    raw_items: dict[str, list[Record]] = {}
    links: dict[Pair, list[Record]] = defaultdict(list)
    unresolved: dict[str, list[Record]] = defaultdict(list)
    reviewed: dict[Pair, Record] = {}
    chiniak_unlocated: list[Record] = []
    for event, evidence in events.items():
        path = APP / "story-arrivals-v2" / f"{event}.json"
        payload: Record = json.loads(checked_bytes(root, str(path), evidence["arrivals_sha256"]))
        if (payload["event_id"], payload["origin_time_utc"]) != (event, evidence["origin_utc"]):
            raise ValueError(f"Unexpected frozen event identity: {event}")
        reports: dict[str, list[Record]] = defaultdict(list)
        for report in payload["reports"]:
            if report["source"] == "ncei" and report["site_id"] is not None:
                reports[report["site_id"]].append(report)
            if event == CHINIAK and report["source"] == "ntwc" and report["site_id"] is None:
                label = str(report["place_text"])
                if re.search(r"\bkodiak\b|\bold harbor\b", label, re.IGNORECASE):
                    chiniak_unlocated.append(
                        dict(
                            report_id=report["report_id"],
                            label=label,
                            site_id=None,
                            source_id=report["source_id"],
                            reason="unlocated_NTWC_row_not_a_station_link",
                        )
                    )
        for place in payload["places"]:
            key = place["site_id"]
            if re.fullmatch(r"coops:[0-9]{7}", key) and place["position_status"] == "reviewed":
                reviewed[event, key[6:]] = place
            if not key.startswith("ncei-native:"):
                continue
            hits, station = alias_candidates(place, registry)
            if station != coastal.candidate(place, registry):
                raise ValueError(
                    f"Reconstructed alias rule differs from frozen roster: {event}/{key}"
                )
            if not hits:
                continue
            evidence_rows: list[Record] = []
            for report in reports[key]:
                source_id = report["source_id"]
                receipt = provenance[source_id]
                path = Path(receipt["local_path"])
                if report["source_sha256"] != receipt["sha256"] or not any(
                    path.is_relative_to(base) for base in NCEI_RAW
                ):
                    raise ValueError(f"Out-of-scope NCEI source: {source_id}")
                if source_id not in raw_items:
                    raw = json.loads(checked_bytes(source_root, str(path), receipt["sha256"]))
                    raw_items[source_id] = raw["items"]
                mapped = native_report(report, raw_items[source_id], place)
                mapped.update(native_path=str(path), native_url=receipt["url"])
                evidence_rows.append(mapped)
            if not evidence_rows:
                raise ValueError(f"Missing raw report link: {event}/{key}")
            record = dict(
                native_site_id=key,
                label=place["label"],
                latitude=place["latitude"],
                longitude=place["longitude"],
                native_reports=evidence_rows,
                registry_aliases=hits,
                selected_registry_id=station,
            )
            if station is not None:
                links[event, station].append(record)
            else:
                within = sum(hit["within_1km"] for hit in hits)
                record["reason"] = "multiple_within_1km" if within > 1 else "same_alias_outside_1km"
                unresolved[event].append(record)
    return links, unresolved, reviewed, chiniak_unlocated


def sensitivities(root: Path) -> dict[Pair, list[Record]]:
    """Retain prior archive comparisons and compare matched API samples without adjustment."""
    bases = table(root, coastal.OUT / "alternates.csv", RECEIPT_HASHES["alternates.csv"])
    alternates = table(root, coastal.OUT / "datum-check.csv", RECEIPT_HASHES["datum-check.csv"])
    master = {(r["event_id"], r["station_id"], r["product"]): r for r in bases}
    if len(master) != len(bases) or len(master) != 14 or len(alternates) != 14:
        raise ValueError("Expected seven archived sensitivity pairs and two products each")
    result: dict[Pair, list[Record]] = defaultdict(list)
    seen: set[tuple[str, str, str]] = set()
    for other in alternates:
        k = other["event_id"], other["station_id"], other["product"]
        if k in seen:
            raise ValueError(f"Duplicate datum sensitivity: {k}")
        seen.add(k)
        base = master[k]
        record: Record = dict(
            product=other["product"],
            archive_source_ids=base["archive_source_ids"].split(";"),
            archive_datum_label=base["archive_datum"],
            archive_units=base["archive_units"],
            archive_locations=json.loads(base["archive_locations"]),
            archive_sensor=base["archive_sensor"],
        )
        samples: dict[str, dict[datetime, float]] = {}
        for datum, row in (("MLLW", base), ("STND", other)):
            start = utc(row["window_start_utc"])
            stop = utc(row["window_end_utc_exclusive"])
            relative = Path(row["alternate_path"])
            status = verify_receipt(
                row | {"url": row["request_url"], "path": str(relative)},
                relative,
                start,
                stop,
                datum,
            )
            if (
                status != 200
                or not relative.is_relative_to(coastal.RAW)
                or row["alternate_datum_requested"] != datum
            ):
                raise ValueError(f"Unexpected datum sensitivity receipt: {k}/{datum}")
            payload = checked_bytes(root, str(relative), row["alternate_sha256"])
            series = parse_coops(payload, k[1], start, stop, k[2])
            samples[datum] = series.values
            raw_median = row["pooled_vs_alternate_median_alternate_minus_reference_m"]
            record[datum] = dict(
                numeric=bool(series.values),
                state=series.state,
                receipt_sha256=row["alternate_sha256"],
                units_requested=row["alternate_units_requested"],
                exact_archive_overlap=int(row["pooled_vs_alternate_exact_overlap_count"]),
                median_alt_minus_archive_m=float(raw_median) if raw_median else None,
            )
        overlap = sorted(set(samples["MLLW"]) & set(samples["STND"]))
        record["common_api_exact_times"] = len(overlap)
        record["median_mllw_minus_stnd_m"] = (
            median(samples["MLLW"][t] - samples["STND"][t] for t in overlap) if overlap else None
        )
        result[k[:2]].append(record)
    return result


def historical_evidence(
    source_root: Path,
    source: Record,
    current_point: Point | None,
) -> Record:
    """Keep verified archived headers distinct from API metadata returned on request."""
    raw = raw_receipt(source_root, source)
    meta = obj(source.get("source_metadata")) if raw == "match" else {}
    loc = points(meta)
    return dict(
        source_id=source["source_id"],
        provider=source["provider"],
        raw_receipt=raw,
        raw_sha256=source.get("source_sha256"),
        processing_status=source["processing_status"],
        location_basis="archived_NOS_header"
        if source["provider"] == "NOS" and meta.get("header_date")
        else "provider_payload_metadata_not_event_epoch"
        if meta
        else "no_verified_location_metadata",
        header_station_id=meta.get("header_station_id", meta.get("id")),
        native_name=meta.get("header_name", meta.get("name")),
        archived_header_date=meta.get("header_date"),
        coordinate_crs=meta.get("coordinate_crs"),
        archive_alias_code=meta.get("link_code"),
        longitude=loc[0] if loc else None,
        latitude=loc[1] if loc else None,
        mdapi_distance_km=distance_km(loc, current_point),
        sensor=source.get("sensor"),
        cadence_seconds=source.get("declared_cadence_seconds"),
        units=source.get("units"),
        datum_label=source.get("vertical_datum"),
        provider_processing=meta.get("processing"),
        first_sample_utc=source.get("first_timestamp_utc"),
        last_sample_utc=source.get("last_timestamp_utc"),
    )


def datum_fields(station: Record, origin: date) -> Record:
    """Describe only the accepted modern datum metadata, not an event-time offset."""
    body = obj(station.get("datums"))
    datums: list[Record] = body.get("datums") or []
    values = {d["name"]: d["value"] for d in datums}
    accepted = body.get("accepted")
    accepted_relation = date_evidence({"established": accepted}, origin)["established"]["relation"]
    periods = body.get("DatumAnalysisPeriod", [])
    return dict(
        datum_epoch=body.get("epoch"),
        datum_units=body.get("units"),
        datum_accepted=accepted,
        datum_accepted_relative_to_event=accepted_relation,
        datum_superseded=body.get("superseded"),
        datum_analysis_periods=json_text(periods),
        datum_control_station=body.get("ctrlStation"),
        orthometric_reference=body.get("OrthometricDatum"),
        modern_mllw_value=values.get("MLLW"),
        modern_stnd_value=values.get("STND"),
        datum_disclaimer=json_text(obj(body.get("disclaimers")).get("disclaimers", [])),
    )


def as_csv(row: Record) -> CSV:
    """Compare audited dictionaries on the exact serialized CSV representation."""
    return {key: "" if value is None else str(value) for key, value in row.items()}


def audit(root: Path, source_root: Path, output: Path) -> None:
    """Verify the frozen public roster and export one row per exact event/station pair."""
    if output.exists():
        raise ValueError("--output must name a new CSV")
    frozen = table(root, coastal.OUT / "roster.csv", RECEIPT_HASHES["roster.csv"])
    roster = coastal.roster(source_root)
    keys = {(r["event_id"], r["station_id"]) for r in roster}
    station_ids = {station for _, station in keys}
    if (
        len(keys) != PAIR_COUNT
        or len(station_ids) != STATION_COUNT
        or [as_csv(r) for r in roster] != frozen
    ):
        raise ValueError("Roster does not replay the 177 event/station pairs and 52 station IDs")
    events = {
        r["event_id"]: r for r in table(root, coastal.BASE / "observations.csv", OBSERVATIONS_SHA)
    }
    reference = {r["station_id"]: r for r in table(root, RECEIPTS)}
    if reference.keys() != station_ids or len(table(root, RECEIPTS)) != STATION_COUNT:
        raise ValueError("Require exactly one metadata receipt per frozen station ID")
    current = {k: metadata(root, r) for k, r in reference.items()}
    registry: list[Record] = [
        s
        for s in json.loads(
            checked_bytes(
                source_root,
                str(coastal.REGISTRY),
                REGISTRY_SHA,
            )
        )["stations"]
        if s["tidal"] and re.fullmatch("[0-9]{7}", s["id"])
    ]
    by_id = {s["id"]: s for s in registry}
    links, unresolved, reviewed, chiniak_unlocated = collect_links(
        root, source_root, events, registry
    )
    if len(links) != LEAD_COUNT or links.keys() != {
        (r["event_id"], r["station_id"]) for r in roster if r["registry_lead"]
    }:
        raise ValueError("Actual NCEI alias leads differ from the frozen roster")
    levels = coastal.audit(roster)
    if [as_csv(r) for r in levels] != table(
        root, coastal.OUT / "water-levels.csv", RECEIPT_HASHES["water-levels.csv"]
    ):
        raise ValueError("Cached observations did not reproduce the 177 frozen water-level rows")
    retries = {
        (r["event_id"], r["station_id"]): r
        for r in table(root, coastal.OUT / "retry-STND.csv", RECEIPT_HASHES["retry-STND.csv"])
    }
    archive_by_pair: dict[Pair, list[Record]] = defaultdict(list)
    manifest_sha = {r["source_manifest_sha256"] for r in events.values()}
    if len(manifest_sha) != 1:
        raise ValueError("Ambiguous waveform source manifest receipt")
    catalog: Record = json.loads(
        checked_bytes(source_root, str(coastal.MANIFEST), manifest_sha.pop())
    )
    for source in catalog["sources"]:
        key = source.get("event_id"), source.get("provider_station_id")
        if key in keys and source.get("provider") in ("NOS", "CO-OPS"):
            archive_by_pair[key].append(source)
    sensitive = sensitivities(root)
    rows: list[Record] = []
    for window in levels:
        event, sid = window["event_id"], window["station_id"]
        key = event, sid
        station, metadata_state = current[sid]
        receipt = reference[sid]
        origin = utc(events[event]["origin_utc"])
        current_point = points(station)
        old_point = points(by_id.get(sid, {}))
        window_meta: Record = (
            json.loads(window["station_metadata"]) if window["station_metadata"] else {}
        )
        window_point = points(window_meta)
        if window_meta.get("id") is not None and str(window_meta["id"]) != sid:
            raise ValueError(f"Water-level receipt station disagrees: {key}")
        site = reviewed.get(key)
        native = [
            r | {"mdapi_distance_km": distance_km(points(r), current_point)}
            for r in links.get(key, [])
        ]
        history = [
            historical_evidence(source_root, row, current_point) for row in archive_by_pair[key]
        ]
        dates = date_evidence(obj(station.get("details")), origin.date())
        retry = retries.get(key, {})
        rows.append(
            dict(
                event_id=event,
                station_id=sid,
                origin_utc=events[event]["origin_utc"],
                label=events[event]["label"],
                stratum=window["stratum"],
                direct_id=window["direct_id"],
                registry_lead=window["registry_lead"],
                fixed_honolulu_reference=window["reference"],
                query_start_utc=window["start_utc"],
                request_product="water_level",
                request_cadence_s=360,
                request_datum="MLLW",
                request_units="metric",
                http_status=window["http_status"],
                window_state=window["state"],
                numeric_bins=window["numeric_bins"],
                verified_clear_bins=window["verified_clear_bins"],
                expected_bins=window["expected_bins"],
                water_level_sha256=window["sha256"],
                window_provider_note=window["provider_note"],
                window_reported_name=window_meta.get("name"),
                window_metadata_lon=window_point[0] if window_point else None,
                window_metadata_lat=window_point[1] if window_point else None,
                window_metadata_to_mdapi_km=distance_km(window_point, current_point),
                stnd_retry_state=retry.get("state"),
                stnd_retry_provider_note=retry.get("provider_note"),
                stnd_retry_sha256=retry.get("sha256"),
                metadata_state=metadata_state,
                metadata_http_status=receipt["http_status"],
                metadata_sha256=receipt["sha256"],
                metadata_url=receipt["url"],
                metadata_checked_utc=receipt["checked_utc"],
                metadata_path=receipt["path"],
                mdapi_station_name=station.get("name"),
                mdapi_lon=current_point[0] if current_point else None,
                mdapi_lat=current_point[1] if current_point else None,
                mdapi_observedst=station.get("observedst"),
                mdapi_tidal=station.get("tidal"),
                registry_name=by_id.get(sid, {}).get("name"),
                registry_to_mdapi_km=distance_km(old_point, current_point),
                mdapi_dates=json_text(dates),
                mdapi_reported_established_relative_to_event=dates.get("established", {}).get(
                    "relation"
                ),
                mdapi_reported_removed_relative_to_event=dates.get("removed", {}).get("relation"),
                **datum_fields(station, origin.date()),
                reviewed_app_place_id=site["site_id"] if site else None,
                reviewed_app_place_label=site["label"] if site else None,
                reviewed_app_to_mdapi_km=distance_km(points(site), current_point) if site else None,
                archived_evidence=json_text(history),
                ncei_registry_leads=json_text(native),
                ncei_unresolved_aliases_for_event=json_text(unresolved.get(event, []))
                if window["reference"]
                else "[]",
                alternate_datum_sensitivities=json_text(sensitive.get(key, [])),
                chiniak_unlocated_ntwc=json_text(chiniak_unlocated)
                if event == CHINIAK and window["reference"]
                else "[]",
                historical_identity_status="not_established_no_instrument_or_datum_continuity_inferred",
            )
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    coastal.write(output, rows)


def main() -> None:
    """Trace public coastal metadata and prior observation receipts offline."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / OUTPUT)
    args = parser.parse_args()
    audit(ROOT, args.source_root, args.output)
    print(f"Wrote {PAIR_COUNT} verified coastal evidence rows → {args.output}")


if __name__ == "__main__":
    main()
