"""Combine the event screens without mixing reports with sampled series."""

import argparse
import csv
import json
from pathlib import Path

from scripts.story.audit_pacific_residuals import write_table
from scripts.story.check_coastal_history import distance_km
from scripts.story.extend_dart_inventory import BASE
from scripts.story.pacific_evidence import reconcile as earlier
from scripts.story.screen_pacific_archives import read_rows
from scripts.story.screen_pacific_observations import Row


def compact_dms(token: str) -> float | None:
    whole, _, digits = token.partition(".")
    if not 3 <= len(digits) <= 4 or max(int(digits[:2]), int(digits[2:])) >= 60:
        return None
    degrees = abs(int(whole)) + int(digits[:2]) / 60 + int(digits[2:]) / 3600
    return -degrees if whole.startswith("-") else degrees


def rows(file: str) -> list[dict[str, str]]:
    with (BASE / file).open() as f:
        return list(csv.DictReader(f))


def coordinates() -> list[Row]:
    results: list[Row] = []
    for x in rows("coastal-history.csv"):
        for a in json.loads(x["archived_evidence"]):
            if a.get("provider") != "NOS":
                continue
            lon, lat = compact_dms(str(a["longitude"])), compact_dms(str(a["latitude"]))
            candidate = (lon, lat) if lon is not None and lat is not None else None
            results.append(
                dict(
                    event_id=x["event_id"],
                    station_id=x["station_id"],
                    source_id=a["source_id"],
                    header_lon=a["longitude"],
                    header_lat=a["latitude"],
                    decimal_distance_km=a["mdapi_distance_km"],
                    alternative_distance_km=distance_km(
                        candidate, (float(x["mdapi_lon"]), float(x["mdapi_lat"]))
                    ),
                    decision="sensitivity only; no coordinate substitution",
                )
            )
    return results


def reconcile() -> list[Row]:
    previous = earlier()
    ids = {x["event_id"] for x in previous}
    jma = read_rows(BASE / "jma-events.csv", "event_id")
    offshore = rows("offshore.csv")
    strict = [x for x in offshore if x["canonical_event_file_row"] == "True"]
    extra = rows("additional.csv")
    legacy = rows("legacy.csv")
    history = rows("coastal-history.csv")
    background = [x for x in rows("background.csv") if x["policy"] == "clear_verified"]
    keys = {(x["event_id"], x["station_year_filename"]) for x in strict + extra}
    if (
        len(offshore),
        len(strict),
        len(extra),
        len(keys),
        len(legacy),
        len(history),
        len(background),
    ) != (891, 885, 247, 1132, 24, 177, 14) or ids != jma.keys():
        raise ValueError("Missing, duplicate or overlapping evidence")
    if any(x["event_id"] not in ids for x in offshore + extra + legacy + history + background):
        raise ValueError("Event outside frozen cohort")
    results: list[Row] = []
    for event in previous:
        e = event["event_id"]
        matched = [x for x in strict if x["event_id"] == e]
        unmatched = [x for x in extra if x["event_id"] == e]
        older = [x for x in legacy if x["event_id"] == e and int(x["window_numeric"])]
        surveys = [x for x in history if x["event_id"] == e]
        shore = event["direct_numeric"] + event["registry_only_numeric"]
        if len(surveys) != event["coastal_queries"]:
            raise ValueError("Inconsistent coastal coverage")
        sn = sum(int(x["usable_unambiguous_timestamps"] or 0) > 0 for x in matched)
        an = sum(int(x["usable_unambiguous_timestamps"] or 0) > 0 for x in unmatched)
        flags = set(event["prior_blockers"].split(";"))
        holds = [
            k
            for k in ("compound_hold", "printed_date", "shared_origin_day", "dry_or_nodata_source")
            if k in flags
        ]
        if any(x["overlapping_event_ids"] not in ("", "[]") for x in matched):
            holds.append("overlapping_windows")
        if not (sn or an):
            holds.append("no_numeric_ndbc")
        if not shore:
            holds.append("no_direct_or_registry_coastal")

        results.append(
            dict(
                event_id=e,
                origin_utc=event["origin_utc"],
                label=event["label"],
                model_status=event["model_status"],
                strict_windows=len(matched),
                strict_numeric=sn,
                additional_windows=len(unmatched),
                additional_numeric=an,
                coastal_numeric_excluding_reference_only=shore,
                post_removal=sum(
                    x["mdapi_reported_removed_relative_to_event"] == "before_event" for x in surveys
                ),
                eligible_backgrounds=sum(
                    x["event_id"] == e and x["background_eligible"] == "True" for x in background
                ),
                legacy_numeric_files=len(older),
                series_found=bool(sn or an or shore or older),
                ntwc_timed=event["timed_ntwc_reports"],
                jma_match=jma[e]["match"],
                jma_minute=jma[e]["minute"],
                specific_holds=";".join(holds),
                onset_validation=event["onset_validation"],
                release_holds="native_geometry;reuse_review",
            )
        )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    dest = parser.parse_args().output_dir
    dest.mkdir(exist_ok=True, parents=True)
    write_table(dest / "events.csv", reconcile())
    write_table(dest / "coordinates.csv", coordinates())
