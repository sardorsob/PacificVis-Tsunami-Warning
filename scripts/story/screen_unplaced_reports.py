"""Census served NTWC reports without assigning any unreviewed map positions."""

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import TypedDict, cast

from scripts.story.audit_replay_coverage import (
    CLOCK_END_MINUTES,
    Event,
    load_arrivals,
    verify_bytes,
)

OUTPUT = Path("artifacts/eda/story/animation-recovery-v1/unplaced.csv")
INDEX_SHA256 = "1ec0d8ad3e4f570c87a6c681ae067ecc57ca16ca15e22cdd911df95a81985986"


class Place(TypedDict):
    site_id: str
    position_status: str
    latitude: float
    longitude: float


class Report(TypedDict):
    report_id: str
    source: str
    place_text: str
    site_id: str | None
    reported_minutes: float | None
    estimate_minutes: float | None


class Arrivals(TypedDict):
    places: list[Place]
    reports: list[Report]


class CensusRow(TypedDict):
    event_id: str
    report_id: str
    paired: int
    reported_in_window: int
    lead_class: str
    historical_events: int
    historical_site_ids: int
    historical_coordinates: int


type History = tuple[str, str, float, float]


def _name(text: str) -> str:
    """Use the whole source label: no alias, substring, accent or punctuation matching."""
    return " ".join(text.split()).casefold()


def _in_window(minute: float | None) -> bool:
    if minute is None:
        return False
    if isinstance(minute, bool) or not math.isfinite(minute):
        raise ValueError("Invalid served NTWC elapsed minutes")
    return 0 <= minute < CLOCK_END_MINUTES


def census(served: Path) -> list[CensusRow]:
    """Pin every served event and arrival, and count only released, unplaced NTWC rows."""
    index = json.loads(verify_bytes(served / "events.json", INDEX_SHA256))
    events: list[Event] = index["events"]
    if (
        index["schema_version"] != "2"
        or index["evidence_state"] != "internal_descriptive_only"
        or len(events) != 49
        or len({event["event_id"] for event in events}) != len(events)
    ):
        raise ValueError("Unexpected event index for the unplaced report census")

    positioned: dict[str, set[History]] = defaultdict(set)
    unplaced: list[tuple[str, Report, bool, bool]] = []
    for event in events:
        event_id = event["event_id"]
        asset = event["arrivals"]
        if asset["path"] != f"story-arrivals-v2/{event_id}.json":
            raise ValueError(f"Unexpected served arrival path: {event_id}")
        arrivals = cast(Arrivals, load_arrivals(served, asset, event_id, event["origin_time_utc"]))
        places = {p["site_id"]: p for p in arrivals["places"]}
        reports = {r["report_id"]: r for r in arrivals["reports"]}
        if len(places) != len(arrivals["places"]) or len(reports) != len(arrivals["reports"]):
            raise ValueError(f"Duplicate report or place IDs: {event_id}")
        for report in reports.values():
            if report["source"] != "ntwc":
                continue
            report_in_window = _in_window(report["reported_minutes"])
            paired = (
                report["reported_minutes"] is not None and report["estimate_minutes"] is not None
            )
            site = report["site_id"]
            if site is None:
                if paired or report_in_window:
                    unplaced.append((event_id, report, paired, report_in_window))
                continue
            place = places.get(site)
            if place is None or place["position_status"] != "reviewed":
                raise ValueError(f"NTWC position requires review: {event_id}/{site}")
            lat, lon = place["latitude"], place["longitude"]
            if not -90 <= lat <= 90 or not -180 <= lon <= 180:
                raise ValueError(f"Invalid reviewed coordinates: {event_id}/{site}")
            name = _name(report["place_text"])
            if name:
                positioned[name].add((event_id, site, lat, lon))

    result: list[CensusRow] = []
    for eid, report, paired, report_in_window in unplaced:
        history: set[History] = (
            {item for item in positioned.get(_name(report["place_text"]), ()) if item[0] != eid}
            if paired
            else set()
        )
        coordinates = len({(lat, lon) for _, _, lat, lon in history})
        if not paired:
            classification = "not_screened_report_only"
        elif coordinates == 0:
            classification = "no_exact_name_lead"
        elif coordinates == 1:
            classification = "single_coordinate_lead_only"
        else:
            classification = "conflicting_coordinates_no_assignment"
        result.append(
            {
                "event_id": eid,
                "report_id": report["report_id"],
                "paired": int(paired),
                "reported_in_window": int(report_in_window),
                "lead_class": classification,
                "historical_events": len({event for event, _, _, _ in history}),
                "historical_site_ids": len({site for _, site, _, _ in history}),
                "historical_coordinates": coordinates,
            }
        )
    if sum(row["paired"] for row in result) != 214:
        raise ValueError("Unexpected unplaced NTWC pair count")
    return sorted(result, key=lambda r: (r["event_id"], r["report_id"]))


def main() -> None:
    """Write a new count-and-classification CSV, never coordinates or raw source fields."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--served-data", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = census(args.served_data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
