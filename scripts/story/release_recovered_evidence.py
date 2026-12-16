"""Freeze an internal, aggregate-only supplement to the reported-times demo."""

import csv
import hashlib
import io
import json
from pathlib import Path

BASE = Path("artifacts/eda/story/pacific-evidence-v1")
VALIDATION = Path("artifacts/eda/story/pacific-validation-v1/events.csv")
RELEASE = Path("artifacts/releases/story-recovered-evidence-v1.json")
MANIFEST = Path("artifacts/logs/runs/2026-12-16__2021__pacific-evidence__6020818/outputs.json")
MANIFEST_SHA = "d703079775a8c820feda1dbddad84959fdc33d93b945f4c701b633cf8b5b6c31"
VALIDATION_SHA = "95f17a6d10e22d7d2a5e9640cb7be673dcfa350e093390eb79703c6d0526990c"


def verified(path: Path, digest: str) -> str:
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected hash: {path}")
    return data.decode()


def coverage() -> dict[str, dict[str, list[int]]]:
    pins = json.loads(verified(MANIFEST, MANIFEST_SHA))

    def read(name: str) -> list[dict[str, str]]:
        path = BASE / name
        return list(csv.DictReader(io.StringIO(verified(path, pins[str(path)]))))

    cohort = read("events.csv")
    counts = {x["event_id"]: {k: [0, 0] for k in ("offshore", "coastal", "legacy")} for x in cohort}
    seen: set[tuple[str, str, str]] = set()
    for name, source, key, numeric in (
        ("offshore.csv", "offshore", "station_year_filename", "usable_unambiguous_timestamps"),
        ("additional.csv", "offshore", "station_year_filename", "usable_unambiguous_timestamps"),
        ("coastal-history.csv", "coastal", "station_id", "numeric_bins"),
        ("legacy.csv", "legacy", "item", "window_numeric"),
    ):
        for row in read(name):
            if name == "offshore.csv" and row["canonical_event_file_row"] != "True":
                continue
            if source == "coastal" and row["stratum"] not in {"direct", "registry_only"}:
                continue
            event = row["event_id"]
            target = (event, source, row[key])
            if event not in counts or target in seen:
                raise ValueError(f"Unreviewed or duplicate archive target: {target}")
            seen.add(target)
            pair = counts[event][source]
            pair[0] += int(int(row[numeric] or 0) > 0)
            pair[1] += 1
    for x in cohort:
        item = counts[x["event_id"]]
        if (
            item["offshore"][0] != int(x["strict_numeric"]) + int(x["additional_numeric"])
            or item["coastal"][0] != int(x["coastal_numeric_excluding_reference_only"])
            or item["legacy"][0] != int(x["legacy_numeric_files"])
        ):
            raise ValueError("Numerical coverage disagrees with the frozen screen")
    return counts


def release(validation: Path = VALIDATION) -> dict[str, object]:
    clocks = list(csv.DictReader(io.StringIO(verified(validation, VALIDATION_SHA))))
    searches = coverage()
    if len(clocks) != 41 or {r["event_id"] for r in clocks} != searches.keys():
        raise ValueError("Unexpected event cohort")
    events: dict[str, object] = {}
    for row in clocks:
        event = row["event_id"]
        precision = {k: int(row[k]) for k in ("minute", "hour", "day", "blank")}
        bins = json.loads(row["bins_json"])
        if (
            len(bins) != 30
            or sum(bins) != precision["minute"]
            or sum(precision.values()) != int(row["instruments"])
            or sum(bins) + int(row["excluded"]) != int(row["instruments"])
        ):
            raise ValueError(f"Unreconciled reports: {event}")
        events[event] = {
            **searches[event],
            "jma": {
                "match": row["match"],
                "originUtc": row["jma_origin_utc"] or None,
                **precision,
                "excluded": int(row["excluded"]),
                "bins": bins,
            },
        }
    return {
        "release_id": RELEASE.stem,
        "decision": "D-032",
        "reviewed_on": "2026-12-16",
        "use": "internal_archive_counts_and_jma_hour_bins_only",
        "public_release_allowed": False,
        "jma_reported_hour_bins_display_allowed": True,
        "archive_search_counts_display_allowed": True,
        "physical_arrival_records_released": 0,
        "arrival_comparison_allowed": False,
        "source_manifest_sha256": MANIFEST_SHA,
        "validation_sha256": VALIDATION_SHA,
        "events": events,
    }


if __name__ == "__main__":
    RELEASE.write_text(json.dumps(release(), sort_keys=True, indent=2) + "\n")
