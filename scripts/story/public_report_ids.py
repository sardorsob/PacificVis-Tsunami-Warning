"""Pair public USGS event IDs with reviewed NOAA source IDs, without report rows."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ATLAS = ROOT / "app/atlas"
MATCHES = ROOT / "artifacts/generated/ntwc-batch/recovery-evidence-review-v1/event-matches.csv"


def main() -> None:
    with MATCHES.open() as stream:
        matches = {
            row["development_event_id"]: int(row["ncei_event_id"])
            for row in csv.DictReader(stream)
            if row["review_status"] == "independently_reviewed"
        }
    ids = {
        event["id"]: matches[event["id"]]
        for event in json.loads((ATLAS / "screened.json").read_text())["events"]
        if not event.get("noaa")
    }
    if len(ids) != 49:
        raise ValueError("Check historical event matches")
    (ATLAS / "reportIds.json").write_text(json.dumps(ids, indent=2) + "\n")


if __name__ == "__main__":
    main()
