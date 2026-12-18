"""Build the internal JMA report replay from pinned bulletin and directory evidence."""

import argparse
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from scripts.story.validate_pacific_clocks import (
    HOURS,
    RAW_ARCHIVE,
    checked,
    clock,
    compare,
    groups,
    indexed,
    observed_time,
    origin_utc,
)

RELEASE = Path("artifacts/releases/story-jma-replay-v1.json")
REVIEW = Path("artifacts/releases/story-recovered-evidence-v1.json")
CLOCKS = Path("artifacts/eda/story/pacific-validation-v1/clocks.csv")
DIRECTORY = RAW_ARCHIVE.with_name("stat_e.txt")
PINS = {
    CLOCKS: "6f18b5b51cc2dcfb8560e6d8c2795dbb58344ff94c276a1678133a12fe5ab5e4",
    DIRECTORY: "b6814649361bd6b29d08e714fec2c1919b6503857c3230f144c0d813bcb72201",
    RAW_ARCHIVE: "709d6b41641e6dfaa76e4cd0d4f354e4b4676393b553161072d9e61312efb8cf",
    REVIEW: "f3916aefc79edf7607d6514c42a09501b54a9583a390d45e12af40fa5f8aa30a",
}
JMA_FILES = "https://www.data.jma.go.jp/eqev/data/bulletin/data/tsunami/"
STATION = re.compile(
    r"([0-9]{5}) +(.+?) +([0-9]{1,2}) +([0-9]{1,2}) +([0-9]{1,3}) +([0-9]{1,2})"
    r"(?: +(?:[0-9]{3}|-)){5} +(\S.*?) *"
)
# Exact JMA origins, not catalog origins or a date-only fuzzy station match.
APPENDICES = {
    "For the earthquake near the north coast of New Guinea on 9 September 2002": (
        "2002-09-08T18:44:23.71Z",
    ),
    "For the Tokachi-oki Earthquake of 2003": ("2003-09-25T19:50:07.42Z",),
    "For the earthquakes SE of the Kii Peninsula on 5 September 2004": (
        "2004-09-05T10:07:07.50Z",
        "2004-09-05T14:57:16.81Z",
    ),
    # This heading gives only a minute. No reviewed replay origin uses this block.
    "For the Niigataken Chuetsu-oki Earthquake of 2007 (10:13 JST 16 July 2007)": (),
}

type Station = dict[str, str | int]
type Directory = dict[datetime | None, dict[str, Station]]


def _directory(data: bytes) -> Directory:
    """Decode nominal angular minutes; isolate every event-specific appendix."""
    directory: Directory = {None: {}}
    active: tuple[datetime | None, ...] = (None,)
    for number, text in enumerate(data.decode("ascii").splitlines(), 1):
        if text.startswith("For "):
            if text not in APPENDICES:
                raise ValueError(f"Unknown JMA directory appendix at line {number}")
            active = tuple(datetime.fromisoformat(t) for t in APPENDICES[text])
            continue
        if not re.match(r"[0-9]", text):
            continue
        match = STATION.fullmatch(text)
        if match is None:
            raise ValueError(f"Malformed JMA directory row at line {number}")
        code, name, latd, latm, lond, lonm, owner = match.groups()
        lat, lon = int(latd) * 60 + int(latm), int(lond) * 60 + int(lonm)
        if int(latm) >= 60 or int(lonm) >= 60 or lat > 90 * 60 or lon > 180 * 60:
            raise ValueError(f"Invalid JMA directory coordinates at line {number}")
        station = dict(code=code, name=name, owner=owner, latMin=lat, lonMin=lon)
        for origin in active:
            entries = directory.setdefault(origin, {})
            if entries.setdefault(code, station) != station:
                raise ValueError(f"Ambiguous JMA directory code {code} at line {number}")
    return directory


def build_replay(root: Path) -> dict[str, Any]:
    """Reconcile the pinned native report roster, clocks, directory and reviewed hourly counts."""
    data = {path: checked(root / path, digest) for path, digest in PINS.items()}
    review = json.loads(data[REVIEW])
    if (
        review["release_id"] != REVIEW.stem
        or review["decision"] != "D-032"
        or review["jma_reported_hour_bins_display_allowed"] is not True
        or review["public_release_allowed"] is not False
    ):
        raise ValueError("Unexpected reviewed JMA cohort")
    approved = {
        datetime.fromisoformat(event["jma"]["originUtc"]): (eid, event["jma"])
        for eid, event in review["events"].items()
        if event["jma"]["match"] == "candidate"
    }
    if len(approved) != 21 or any(t.utcoffset() != timedelta(0) for t in approved):
        raise ValueError("Unexpected reviewed JMA origin roster")
    rows = indexed(data[CLOCKS], "source_line")
    directory = _directory(data[DIRECTORY])
    events: dict[str, Any] = {}
    seen_origins: set[datetime] = set()
    for origins, members in groups(data[RAW_ARCHIVE]):
        for _, header in origins:
            origin = origin_utc(header)
            if origin not in approved:
                continue
            if origin in seen_origins:
                raise ValueError(f"Ambiguous native JMA origin: {origin}")
            seen_origins.add(origin)
            event_id, reviewed = approved[origin]
            stations = directory[None] | directory.get(origin, {})
            bins = [0] * HOURS
            reports: list[dict[str, Any]] = []
            for line, raw in members:
                code = raw[1:6].decode("ascii")
                observed = raw[25:31].decode("ascii").rstrip()
                travel = raw[32:36].decode("ascii").strip()
                precision, stamp = observed_time(origin, observed)
                seconds, residual, status, hour = clock(origin, precision, stamp, travel)
                # The frozen CSV writes None as an empty cell; native fields must agree.
                compare(
                    rows.pop(str(line), {}),
                    {
                        "event_id": event_id,
                        "station_code": code,
                        "instrument": raw[10:11].decode("ascii").strip(),
                        "observed_jst_day_hhmm": observed,
                        "reported_travel_hhmm": travel,
                        "jma_origin_utc": origin.isoformat(),
                        "precision": precision,
                        "observed_utc": stamp.isoformat() if stamp else "",
                        "elapsed_seconds": seconds if seconds is not None else "",
                        "residual_seconds": residual if residual is not None else "",
                        "status": status,
                        "hour_bin": hour if hour is not None else "",
                    },
                    f"JMA report line {line}",
                )
                if hour is None:
                    continue
                if seconds is None or code not in stations:
                    raise ValueError(f"Missing time or station directory entry at JMA line {line}")
                bins[hour] += 1
                reports.append({**stations[code], "line": line, "seconds": seconds})
            if bins != reviewed["bins"] or len(reports) != reviewed["minute"]:
                raise ValueError(f"Replay disagrees with reviewed JMA counts: {event_id}")
            if reports:
                events[event_id] = {
                    "originUtc": reviewed["originUtc"],
                    "reports": sorted(reports, key=lambda r: (r["seconds"], r["line"])),
                }
    if rows or seen_origins != approved.keys():
        raise ValueError("Replay disagrees with reviewed native JMA membership")
    if len(events) != 16 or sum(len(event["reports"]) for event in events.values()) != 201:
        raise ValueError("Unexpected JMA replay dimensions")
    return {
        "schema_version": 1,
        "scope": "internal_directory_replay_only",
        "release_id": RELEASE.stem,
        "decision": "D-032",
        "public_release_allowed": False,
        "arrival_comparison_allowed": False,
        "physical_arrival_records_released": 0,
        "provenance": {
            "inputs": {path.as_posix(): digest for path, digest in PINS.items()},
            "bulletin_url": JMA_FILES + RAW_ARCHIVE.name,
            "directory_url": JMA_FILES + DIRECTORY.name,
            "directory_coordinates": "Nominal angular minutes; horizontal datum unspecified",
            "time_basis": "Complete JMA reports, seconds since the bulletin's own origin",
        },
        "events": events,
    }


def main() -> None:
    """Write a fresh, complete replay file; do not overwrite an existing release."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    text = json.dumps(build_replay(args.source_root), indent=2, sort_keys=True) + "\n"
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(text)


if __name__ == "__main__":
    main()
