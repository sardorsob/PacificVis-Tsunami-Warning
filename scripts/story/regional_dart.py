"""Public NDBC telemetry availability around three regional experiments."""

import csv
import gzip
import json
import re
from datetime import datetime, timedelta
from hashlib import sha256
from typing import Any

from scripts.story.audit_pacific_dart import (
    INDEX_SHA,
    NDBC_URL,
    parse_telemetry,
    summarize_telemetry,
)
from scripts.story.retain_travel import ROOT, STORY

OUT = STORY / "regional-dart-v1"
RAW = ROOT / "data/raw/regional-dart-v1"
PREFIX = {"tocopilla": "324", "hojancha": "434", "haida": "464"}


def screen() -> list[dict[str, Any]]:
    index = (RAW / "index.html").read_bytes()
    receipt = json.loads((OUT / "receipt.json").read_bytes())
    if sha256(index).hexdigest() != INDEX_SHA or receipt["base"] != NDBC_URL:
        raise ValueError("Unverified station index")
    rows: list[dict[str, Any]] = []
    with (STORY / "offshore-observations-v1/events.csv").open() as stream:
        events = {r["case"]: r for r in csv.DictReader(stream)}
    for case, prefix in PREFIX.items():
        event = events[case]
        start = datetime.fromisoformat(event["origin_utc"])
        names = sorted(
            set(re.findall(f'href="({prefix}[0-9]{{2}}t{start.year}[.]txt[.]gz)"', index.decode()))
        )
        for name in names:
            data = (RAW / name).read_bytes()
            if sha256(data).hexdigest() != receipt["sha256"][name]:
                raise ValueError("Unverified telemetry")
            samples = parse_telemetry(gzip.decompress(data), start.year)
            minute = [s for s in samples if s[1] == "2"]
            rows.append(
                dict(
                    case=case,
                    file=name,
                    origin_utc=event["origin_utc"],
                    source_fit=event["source_fitting"],
                    validation="withheld",
                    mode2_pre=summarize_telemetry(minute, start - timedelta(hours=1), start),
                    mode2_post=summarize_telemetry(minute, start, start + timedelta(hours=2)),
                    first24=summarize_telemetry(samples, start, start + timedelta(minutes=24)),
                    first2h=summarize_telemetry(samples, start, start + timedelta(hours=2)),
                )
            )
    if {r["file"] for r in rows} != set(receipt["sha256"]):
        raise ValueError("Incomplete station audit")
    return rows


if __name__ == "__main__":
    rows = screen()
    with (OUT / "windows.json").open("x") as handle:
        handle.write(json.dumps(rows, indent=2) + "\n")
