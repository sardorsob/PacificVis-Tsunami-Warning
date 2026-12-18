"""Reconcile archived and newly acquired evidence without changing any release decision."""

import argparse
import csv
from collections import defaultdict
from pathlib import Path
from typing import Any

from scripts.story.expand_pacific_windows import write
from scripts.story.fetch_pacific_windows import BASE, OUT, ROOT
from scripts.story.screen_pacific_archives import read_rows

type Rows = list[dict[str, str]]


def reconcile() -> list[dict[str, Any]]:
    frozen = read_rows(ROOT / BASE / "blockers.csv", "event_id")
    if len(frozen) != 41:
        raise ValueError("Unexpected cohort")

    def grouped(name: str, size: int, keys: tuple[str, ...]) -> dict[str, Rows]:
        index: dict[str, Rows] = defaultdict(list)
        with (ROOT / OUT / name).open() as file:
            rows = list(csv.DictReader(file))
        if len(rows) != size or len({tuple(r[k] for k in keys) for r in rows}) != size:
            raise ValueError(f"Missing or duplicate keys in {name}")
        for r in rows:
            key = r["event_id"]
            if (
                key not in frozen
                or r.get("origin_utc", frozen[key]["origin_utc"]) != frozen[key]["origin_utc"]
            ):
                raise ValueError(f"Unknown or changed event: {key}")
            index[key].append(r)
        return index

    by_station = ("event_id", "station_id")
    water = grouped("water-levels.csv", 177, by_station)
    dart = grouped("dart-windows.csv", 95, ("event_id", "deployment_id"))
    residual = grouped("residual-windows.csv", 42, (*by_station, "block_start_hour"))
    reports = grouped("report-comparisons.csv", 261, ("report_id",))
    result: list[dict[str, Any]] = []
    for key, event in frozen.items():
        if sum(r["reference"] == "True" for r in water[key]) != 1:
            raise ValueError(f"Missing or duplicate reference: {key}")
        if any(
            r["physical_onset_validation"] != "blocked_no_independently_reviewed_pick_manifest"
            for r in reports[key]
        ):
            raise ValueError("Review required before changing validation status")
        numeric = [r for r in water[key] if r["state"] == "numeric"]
        sites = {
            r["ndbc_station_year_filename"]
            for r in dart[key]
            if int(r["window_valid_height_rows"] or 0) > 0
        }
        result.append(
            dict(
                event_id=key,
                origin_utc=event["origin_utc"],
                label=event["label"],
                coastal_queries=len(water[key]),
                **{
                    s + "_numeric": sum(r["stratum"] == s for r in numeric)
                    for s in ("direct", "registry_only", "reference_only")
                },
                coastal_full_clear=sum(r["verified_clear_bins"] == "360" for r in numeric),
                coastal_no_data=sum(r["state"] == "provider_no_data" for r in water[key]),
                coastal_http_errors=sum(r["state"] == "http_failure" for r in water[key]),
                dart_candidates=len(dart[key]),
                dart_numeric_station_years=len(sites),
                residual_blocks=len(residual[key]),
                supported_post_blocks_with_baseline=sum(
                    r["linked_to_pre_block"] == "True" for r in residual[key]
                ),
                timed_ntwc_reports=len(reports[key]),
                descriptive_pairs=sum(r["status"] == "compared_descriptive" for r in reports[key]),
                missing_location=sum(r["status"] == "location_missing" for r in reports[key]),
                dry_target=sum(r["status"] == "station_dry" for r in reports[key]),
                model_status=event["model_status"],
                prior_blockers=event["blockers"],
                onset_validation="blocked_no_independent_picks",
            )
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    write(parser.parse_args().output, reconcile())
