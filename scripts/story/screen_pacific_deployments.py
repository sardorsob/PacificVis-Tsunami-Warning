"""Date-only screen of the 41 frozen gaps against Pacific NOAA DART deployments."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts.story.screen_pacific_archives import BASELINE, BUNDLE, CACHE, read_rows  # noqa: E402

INVENTORY = CACHE / "dart_inventory.json"
INVENTORY_SHA256 = "bf61f3da7acee726f9193ea920b5d234eeffdf0fdbf9879d5d793d240bb69f1f"
CLASSES = ("report_15sec", "report_15min")
type Row = dict[str, str | int]


@dataclass(frozen=True)
class Deployment:
    id: str
    group: str
    class_name: str
    start: date
    end: date


def load_deployments(root: Path) -> list[Deployment]:
    payload = (root / INVENTORY).read_bytes()
    if sha256(payload).hexdigest() != INVENTORY_SHA256:
        raise ValueError("NOAA DART inventory SHA-256 mismatch")
    records: list[dict[str, Any]] = json.loads(payload)["regions"]["Pacific"]["deployments"]
    deployments: list[Deployment] = []
    for record in records:
        item = Deployment(
            record["id"],
            record["group"],
            record["className"],
            date.fromisoformat(record["start"]),
            date.fromisoformat(record["end"]),
        )
        if not item.id or not item.group or item.class_name not in CLASSES or item.end < item.start:
            raise ValueError(f"Unexpected deployment identity/class/dates: {item.id}")
        if (item.start.isoformat(), item.end.isoformat()) != (record["start"], record["end"]):
            raise ValueError(f"Unexpected noncanonical deployment dates: {item.id}")
        deployments.append(item)
    if len(deployments) != 368 or len({d.id for d in deployments}) != 368:
        raise ValueError("Expected 368 distinct Pacific deployment IDs")
    return deployments


def screen_day(day: date, deployments: Sequence[Deployment]) -> Row:
    groups: dict[str, list[dict[str, str]]] = {"strict_inside": [], "boundary_only": []}
    for d in sorted(deployments, key=lambda deployment: deployment.id):
        if d.start < day < d.end:
            group, relation = "strict_inside", "strictly_inside"
        elif day in (d.start, d.end):
            group = "boundary_only"
            relation = (
                "start_and_end_day"
                if d.start == d.end
                else "start_day"
                if day == d.start
                else "end_day"
            )
        else:
            continue
        groups[group].append(
            dict(
                id=d.id,
                group=d.group,
                className=d.class_name,
                start=d.start.isoformat(),
                end=d.end.isoformat(),
                relation=relation,
            )
        )
    result: Row = {}
    for group, candidates in groups.items():
        result[f"{group}_count"] = len(candidates)
        for name in CLASSES:
            result[f"{group}_{name}_count"] = sum(c["className"] == name for c in candidates)
        result[f"{group}_candidates_json"] = json.dumps(candidates, separators=(",", ":"))
    return result


def audit(root: Path) -> list[Row]:
    coverage_path = root / BASELINE / "coverage.csv"
    coverage = read_rows(coverage_path, "event_id")
    archive = read_rows(root / BUNDLE / "archives.csv", "event_id")
    if len(coverage) != 41 or coverage.keys() != archive.keys():
        raise ValueError("Expected the same 41 frozen coverage and archive event IDs")
    coverage_sha = sha256(coverage_path.read_bytes()).hexdigest()
    deployments = load_deployments(root)
    rows: list[Row] = []
    for event_id, event in coverage.items():
        origin = datetime.fromisoformat(event["origin_utc"])
        if (
            origin.utcoffset() != timedelta(0)
            or event["origin_utc"] != archive[event_id]["origin_utc"]
        ):
            raise ValueError(f"Unexpected or changed frozen UTC origin: {event_id}")
        rows.append(
            dict(
                event_id=event_id,
                origin_utc=event["origin_utc"],
                origin_utc_day=origin.date().isoformat(),
                label=event["label"],
                component_scope=event["component_scope"],
                coverage_sha256=coverage_sha,
                inventory_path=str(INVENTORY),
                inventory_sha256=INVENTORY_SHA256,
                inventory_region="Pacific",
                **screen_day(origin.date(), deployments),
                date_rule="Strict start < UTC origin day < end; boundary separate; TZ unknown",
                disposition="Inventory candidates only; coverage, observations and signal unknown",
            )
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = audit(ROOT)
    with args.output.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
