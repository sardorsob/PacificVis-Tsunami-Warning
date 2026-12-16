"""Reconcile the 41 public contour gaps without inferring new release eligibility."""

import argparse
import csv
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from scripts.story.screen_pacific_archives import BASELINE, BUNDLE, ROOT

type Row = dict[str, str]
FROZEN = {
    "coverage": "1de5168133799cd86134355648422c6af07f1c75ba957f3a73023b361a3336ea",
    "recovery": "2aa6582ee4730d22a092953e51b0299245313ac70c833a53cd0bb93bbc9e41ce",
}


def read(name: str) -> list[Row]:
    path = ROOT / (BASELINE if name in FROZEN else BUNDLE) / f"{name}.csv"
    if name in FROZEN and sha256(path.read_bytes()).hexdigest() != FROZEN[name]:
        raise ValueError(f"Changed frozen input: {name}")
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def aligned(events: list[Row], rows: list[Row]) -> dict[str, Row]:
    index = {r["event_id"]: r for r in rows}
    if len(index) != len(rows) or set(index) != {e["event_id"] for e in events}:
        raise ValueError("Duplicate, missing or out-of-scope ID")
    for event in events:
        if any(index[event["event_id"]][k] != event[k] for k in ("origin_utc", "label")):
            raise ValueError("Event time or label drift")
    return index


def blockers(event: Row, recovery: Row, status: str) -> list[str]:
    """Independent holds can overlap. A successful calculation never clears a source hold."""
    compound = event["component_scope"] == "compound_unresolved"
    if compound != (status == "compound_hold"):
        raise ValueError("Compound hold not respected")
    flags = ["native_geometry", "reuse_review"]
    if not event["static_map_url"]:
        flags.append("no_reviewed_ntwc_image")
    if event["event_id"] == "usb000sk6k":
        flags.append("printed_date")
    if event["event_id"] == "usp000gsmz":
        flags.append("wake_reference")
    if status in ("compound_hold", "dry_or_nodata_source", "failed", "unrun_budget"):
        flags.append(status)
    elif status != "complete":
        raise ValueError(f"Unfinished or unknown run: {status}")
    if not int(recovery["app_stations"]):
        flags.append("no_viewer_records")
        if int(recovery["display_eligible_sites"]) < 3:
            flags.append("below_three_sites")
    if not int(recovery["prior_source_ids"]):
        flags.append("no_prior_sources")
    if recovery["other_series_codes_not_verified_sites"]:
        flags.append("verify_series_identity")
    flags.extend(
        k for k in ("unparsed", "provider_unavailable", "missing_download") if int(recovery[k])
    )
    return flags


def reconcile() -> list[Row]:
    events = read("coverage")
    dates = Counter(e["origin_utc"][:10] for e in events)
    prior, archives, deployments, observations, models = (
        aligned(events, read(name))
        for name in ("recovery", "archives", "deployments", "observations", "models")
    )
    rows: list[Row] = []
    for event in events:
        key = event["event_id"]
        before, archive, dart, obs, model = (
            stream[key] for stream in (prior, archives, deployments, observations, models)
        )
        status = model["status"]
        flags = blockers(event, before, status)
        if dates[event["origin_utc"][:10]] > 1:
            flags.append("shared_origin_day")
        if any(
            stream["component_scope"] != event["component_scope"] for stream in (obs, archive, dart)
        ):
            raise ValueError(f"Component mismatch: {key}")
        if obs["app_record_sites"] != before["app_stations"]:
            raise ValueError(f"Record mismatch: {key}")
        unmatched = int(obs["app_record_sites"]) - int(obs["app_record_metrics_match"])
        if unmatched:
            flags.append("display_coverage_mismatch")
        if any(
            hit["href_date_tokens"] and hit["day"] not in hit["href_date_tokens"]
            for hit in json.loads(archive["pmel_index_evidence"])
        ):
            flags.append("pmel_link_date")
        if archive["pmel_index_status"] == "adjacent_day_near_lead_only":
            flags.append("pmel_adjacent_day")
        count = int(dart["strict_inside_count"])
        if not count:
            flags.append("no_dart_interval")
        if unmatched:
            action = "Reconcile displayed file with pooled coverage; recheck site gate"
        elif "compound_hold" in flags or "printed_date" in flags:
            action = "Resolve source sequence or printed clock before attribution"
        elif "wake_reference" in flags:
            action = "Check Wake sensor, processing history and vertical reference"
        elif "unparsed" in flags:
            action = "Resolve provider clock, date and units before parsing"
        elif "verify_series_identity" in flags and "no_viewer_records" in flags:
            action = "Check instrument identity, epoch, units and datum"
        elif "pmel_link_date" in flags:
            action = "Compare PMEL link date with source event clock and location"
        elif "shared_origin_day" in flags:
            action = "Separate same-day event windows before attributing any DART signal"
        elif "no_prior_sources" in flags:
            action = (
                "Check dated DART files, position and time support"
                if count
                else "Seek older coastal archives or marigrams"
            )
        elif "dry_or_nodata_source" in flags:
            action = "Seek documented source geometry; do not relocate the catalog point"
        else:
            action = before["suggested_check"]
        rows.append(
            dict(
                event_id=key,
                origin_utc=event["origin_utc"],
                label=event["label"],
                pmel_date_screen=archive["pmel_index_status"],
                ncei_inventory_2026_12_16="HTTP 503",
                ntwc_image=before["ntwc_jpeg"],
                dart_interval_leads=str(count),
                displayed_records=obs["app_record_sites"],
                records_with_gaps=obs["app_record_any_missing_or_unusable"],
                records_passing_support=obs["app_record_window_qc_pass"],
                display_metric_mismatches=str(unmatched),
                unparsed_formats=obs["unparsed_format_families"],
                model_status=status,
                gebco_source=model["gebco_source_state"],
                etopo_source=model["etopo_source_state"],
                blockers=";".join(flags),
                next_check=action,
            )
        )
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    result = reconcile()
    with parser.parse_args().output.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(result[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(result)
