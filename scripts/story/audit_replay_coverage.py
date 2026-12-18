"""Census of the served historical replay's timed point marks and recovery leads."""

import argparse
import csv
import io
import json
from hashlib import sha256
from pathlib import Path
from typing import TypedDict

ROOT = Path(__file__).resolve().parents[2]
STORY = ROOT / "artifacts/eda/story"
INDEX_SHA256 = "1ec0d8ad3e4f570c87a6c681ae067ecc57ca16ca15e22cdd911df95a81985986"
INPUTS = {
    "contour-coverage/2026-12-16__1704__contour-coverage__84125d5/recovery.csv":
        "2aa6582ee4730d22a092953e51b0299245313ac70c833a53cd0bb93bbc9e41ce",
    "pacific-coverage-v1/models.csv":
        "b417abb947a6dcc169971ae21e699c5d27bf51c9be684714bbc4cfc611c060f7",
    "pacific-coverage-v1/blockers.csv":
        "4af2ab8ceeed8d2cdd66a6c10c4a189e1e9584698466806d6c3cfe8ce01e8cdd",
}
GROUPS = ("ntwc_reported", "ntwc_estimate", "ncei_unflagged", "ncei_doubtful")
METRICS = ("marks", "positions", "times", "position_times")
CLOCK_END_MINUTES = 30 * 60


class Place(TypedDict):
    site_id: str
    x: int
    y: int


class Report(TypedDict):
    source: str
    site_id: str | None
    reported_minutes: float | None
    estimate_minutes: float | None
    source_flags: list[str]


class TimedPoints(TypedDict):
    places: list[Place]
    reports: list[Report]


class Asset(TypedDict):
    path: str
    sha256: str
    bytes: int


class Counts(TypedDict):
    stations: int


class Event(TypedDict):
    event_id: str
    origin_time_utc: str
    label: str
    layers: object
    arrivals: Asset
    counts: Counts


def count_marks(arrivals: TimedPoints) -> dict[str, tuple[int, int, int, int]]:
    """Match the map's [0, 30 h) window; count marks, xy, minutes and xy/minute pairs."""
    places = {p["site_id"]: (p["x"], p["y"]) for p in arrivals["places"]}
    groups: dict[str, list[tuple[tuple[int, int], float]]] = {k: [] for k in GROUPS}
    for r in arrivals["reports"]:
        site = r["site_id"]
        if site is None:
            continue
        if site not in places:
            raise ValueError(f"unlisted place: {site}")
        if r["source"] == "ntwc":
            fields = (
                ("ntwc_reported", r["reported_minutes"]),
                ("ntwc_estimate", r["estimate_minutes"]),
            )
        elif r["source"] == "ncei" and r["source_flags"] in ([], ["doubtful"]):
            kind = "ncei_doubtful" if r["source_flags"] else "ncei_unflagged"
            fields = ((kind, r["reported_minutes"]),)
        else:
            raise ValueError(f"unsupported source or flags: {r['source']}")
        for kind, minute in fields:
            if minute is not None and 0 <= minute < CLOCK_END_MINUTES:
                groups[kind].append((places[site], minute))
    return {
        k: (len(marks), len({xy for xy, _ in marks}), len({t for _, t in marks}), len(set(marks)))
        for k, marks in groups.items()
    }


def verify_bytes(path: Path, digest: str, size: int | None = None) -> bytes:
    data = path.read_bytes()
    if (size is not None and len(data) != size) or sha256(data).hexdigest() != digest:
        raise ValueError(f"served byte count or SHA-256 mismatch: {path}")
    return data


def load_arrivals(root: Path, ref: Asset, event_id: str, origin_utc: str) -> TimedPoints:
    path = root / ref["path"]
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"report asset outside served data directory: {path}")
    a = json.loads(verify_bytes(path, ref["sha256"], ref["bytes"]))
    release = a["release"]
    if (
        a["event_id"] != event_id
        or a["origin_time_utc"] != origin_utc
        or a["evidence_state"] != "internal_descriptive_only"
        or release["release_id"] != "story-reported-times-v1"
        or release["reported_arrival_display_allowed"] is not True
        or release["estimate_difference_display_allowed"] is not True
        or release["physical_arrival_records_released"] != 0
    ):
        raise ValueError(f"event identity or display permission mismatch: {path}")
    return a


def audit(served_data: Path) -> list[dict[str, str | int]]:
    index = verify_bytes(served_data / "events.json", INDEX_SHA256)
    entries: list[Event] = json.loads(index)["events"]
    missing = [entry for entry in entries if entry["layers"] is None]
    expected = {e["event_id"]: (e["origin_time_utc"], e["label"]) for e in missing}
    if len(entries) != 49 or len(missing) != 41 or len(expected) != 41:
        raise ValueError("expected the 49-event development release with 41 contour gaps")
    tables: list[dict[str, dict[str, str]]] = []
    for name, digest in INPUTS.items():
        data = verify_bytes(STORY / name, digest)
        rows = list(csv.DictReader(io.StringIO(data.decode("utf-8"))))
        if len(rows) != len(expected) or {
            r["event_id"]: (r["origin_utc"], r["label"]) for r in rows
        } != expected:
            raise ValueError(f"event identity mismatch in {name}")
        tables.append({r["event_id"]: r for r in rows})
    recovery, models, blockers = tables
    output: list[dict[str, str | int]] = []
    for e in missing:
        event_id = e["event_id"]
        r, m, b = recovery[event_id], models[event_id], blockers[event_id]
        arrivals = load_arrivals(served_data, e["arrivals"], event_id, e["origin_time_utc"])
        counts = count_marks(arrivals)
        output.append({
            "event_id": event_id,
            "origin_utc": e["origin_time_utc"],
            "label": e["label"],
            "served_report_sha256": e["arrivals"]["sha256"],
            "served_station_traces": e["counts"]["stations"],
            **{f"{kind}_{metric}": value for kind, values in counts.items()
               for metric, value in zip(METRICS, values, strict=True)},
            "ntwc_jpeg_research_only": r["ntwc_jpeg"],
            "pmel_date_geography_lead_only": r["nctr_lead_only"],
            "pmel_index_date_screen": b["pmel_date_screen"],
            "paired_calculation_research_only": m["status"],
            "paired_absolute_mean_difference_min": m["absolute_mean_difference_min"],
        })
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--served-data", type=Path, required=True, help="Directory containing events.json"
    )
    parser.add_argument("--output", type=Path, required=True, help="New event-level CSV")
    args = parser.parse_args()
    rows = audit(args.served_data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
