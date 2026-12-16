"""Screen every frozen origin with documented station keys and separate search leads."""

import argparse
import csv
import json
import re
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from math import asin, cos, radians, sin, sqrt
from pathlib import Path
from typing import Any

from scripts.story.audit_pacific_alternates import csv_rows, parse_coops, verify_receipt
from scripts.story.fetch_pacific_windows import BASE, OUT, RAW, ROOT, fetch, seven

type Row = dict[str, Any]
type Pair = tuple[str, str]
REFERENCE = "1612340"  # Fixed Honolulu station; not evidence of any event arrival.
MANIFEST = Path("data/processed/arrival-waveforms/foundation-v5/manifest.json")
REGISTRY = Path("data/raw/registries/coops-historicwl-list-20261031.json")


def candidate(place: Row, stations: list[Row]) -> str | None:
    """Unique first comma-delimited label and <=1 km; discovery only."""
    hits: list[str] = []
    lat, lon = radians(place["latitude"]), radians(place["longitude"])
    label = place["label"].split(",")[0].strip().upper()
    for s in stations:
        if not label or s["name"].split(",")[0].strip().upper() != label:
            continue
        y = radians(s["lat"])
        a = sin((y - lat) / 2) ** 2 + cos(lat) * cos(y) * sin((radians(s["lng"]) - lon) / 2) ** 2
        if 12742 * asin(sqrt(min(1, a))) <= 1:
            hits.append(s["id"])
    return hits[0] if len(hits) == 1 else None


def windows(events: dict[str, Row], direct: set[Pair], leads: set[Pair]) -> list[Row]:
    rows: list[Row] = []
    for k, s in sorted(direct | leads | {(k, REFERENCE) for k in events}):
        start = datetime.fromisoformat(events[k]["origin_utc"]) - timedelta(hours=6)
        rows.append(
            dict(
                event_id=k,
                station_id=s,
                start_utc=start.isoformat(),
                direct_id=(k, s) in direct,
                registry_lead=(k, s) in leads,
                reference=s == REFERENCE,
            )
        )
    return rows


def verified(path: Path, digest: str) -> bytes:
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Changed input: {path.name}")
    return data


def roster(source: Path) -> list[Row]:
    events = {
        e["event_id"]: e
        for e in csv.DictReader(
            verified(
                ROOT / BASE / "observations.csv",
                "a416610ad21f4135c1e556867b324cb6a802044441076f00491e0c3e20bbb9ab",
            )
            .decode()
            .splitlines()
        )
    }
    manifest = json.loads(
        verified(source / MANIFEST, next(iter(events.values()))["source_manifest_sha256"])
    )
    registry = json.loads(
        verified(
            source / REGISTRY, "61b6c61409459bd188ed7af4a164127e8432e57174913003c44feb1d6642be7e"
        )
    )
    sites = [s for s in registry["stations"] if s["tidal"] and re.fullmatch("[0-9]{7}", s["id"])]
    direct = {
        (x["event_id"], x["provider_station_id"])
        for x in manifest["sources"]
        if x.get("event_id") in events
        and x.get("provider") in ("NOS", "CO-OPS")
        and re.fullmatch("[0-9]{7}", str(x.get("provider_station_id")))
    }
    leads: set[Pair] = set()
    for k, e in events.items():
        bundle = json.loads(
            verified(
                ROOT / f"app/demo-public/data/story-arrivals-v2/{k}.json", e["arrivals_sha256"]
            )
        )
        if bundle["event_id"] != k or bundle["origin_time_utc"] != e["origin_utc"]:
            raise ValueError("Unexpected event")
        for place in bundle["places"]:
            key = place["site_id"]
            if re.fullmatch("coops:[0-9]{7}", key) and place["position_status"] == "reviewed":
                direct.add((k, key[6:]))
            elif key.startswith("ncei-native:") and (sid := candidate(place, sites)):
                leads.add((k, sid))
    return windows(events, direct, leads)


def write(path: Path, rows: list[Row]) -> None:
    with path.open("x", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def classify(row: Row) -> str:
    return (
        "direct"
        if row["direct_id"]
        else "registry_only"
        if row["registry_lead"]
        else "reference_only"
    )


def datum_retry() -> list[tuple[str, str, datetime]]:
    rows = csv_rows(
        verified(
            ROOT / OUT / "water-levels.csv",
            "f6e65b70ffb8b72651fb2af42e6b2fbff4e2a006a3904ec4c2d89d052f950721",
        )
    )
    return [
        (r["event_id"], r["station_id"], datetime.fromisoformat(r["start_utc"]))
        for r in rows
        if r["http_status"] == "400" and r["station_id"] == "9963950"
    ]


def audit(rows: list[Row], retry: bool = False) -> list[Row]:
    names = ("retry-receipts.csv",) if retry else ("seven-receipts.csv", "expansion-receipts.csv")
    receipts = [
        r
        for name in names
        for r in csv_rows((ROOT / OUT / name).read_bytes())
        if r["product"] == "water_level"
    ]
    index = {(r["event_id"], r["station_id"]): r for r in receipts}
    if len(index) != len(receipts) or index.keys() != {
        (x["event_id"], x["station_id"]) for x in rows
    }:
        raise ValueError("Unexpected receipt keys")
    result: list[Row] = []
    for item in rows:
        key, station = item["event_id"], item["station_id"]
        start = datetime.fromisoformat(item["start_utc"])
        stop = start + timedelta(hours=36)
        rec = index[key, station]
        path = RAW / key / station / ("water_level-STND.json" if retry else "water_level.json")
        status = verify_receipt(rec, path, start, stop, "STND" if retry else "MLLW")
        row = dict(
            **item,
            stratum=classify(item),
            http_status=status,
            sha256=rec["sha256"],
            state="http_failure",
            provider_note="",
            numeric_bins=None,
            verified_clear_bins=None,
            expected_bins=360,
            flags="",
            station_metadata="",
        )
        if status == 200:
            data = verified(ROOT / path, rec["sha256"])
            series = parse_coops(data, station, start, stop, "water_level")
            state = series.state
            if state == "provider_error" and "no data" in series.metadata["message"].lower():
                state = "provider_no_data"
            row.update(
                state=state,
                provider_note=series.metadata.get("message", ""),
                station_metadata=json.dumps(series.metadata, sort_keys=True),
                flags=json.dumps(series.provider_flags, sort_keys=True),
            )
            if series.state != "provider_error":
                good: set[int] = set()
                for point in json.loads(data)["data"]:
                    if point.get("q") == "v" and point.get("f") == "0,0,0,0":
                        stamp = datetime.strptime(point["t"], "%Y-%m-%d %H:%M").replace(tzinfo=UTC)
                        if stamp in series.values:
                            good.add(int((stamp - start).total_seconds() // 360))
                row.update(numeric_bins=series.qc["usable_bins"], verified_clear_bins=len(good))
                if not 0 <= len(good) <= int(str(series.qc["usable_bins"])) <= 360:
                    raise ValueError("Unexpected coverage")
        result.append(row)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source-root", type=Path, required=True)
    choice = p.add_mutually_exclusive_group(required=True)
    choice.add_argument("--output", type=Path)
    choice.add_argument("--audit", type=Path)
    choice.add_argument("--fetch", action="store_true")
    choice.add_argument("--fetch-retry", action="store_true")
    choice.add_argument("--audit-retry", type=Path)
    args = p.parse_args()
    rows = roster(args.source_root)
    if args.fetch_retry:
        fetch(datum_retry(), ("water_level",), ROOT / OUT / "retry-receipts.csv", "STND")
    elif args.audit_retry:
        retry_ids = {e for e, _, _ in datum_retry()}
        retry_rows = [
            x for x in rows if x["station_id"] == "9963950" and x["event_id"] in retry_ids
        ]
        write(args.audit_retry, audit(retry_rows, True))
    elif args.audit:
        write(args.audit, audit(rows))
    elif args.fetch:
        existing = set(seven())
        keys = [
            (x["event_id"], x["station_id"], datetime.fromisoformat(x["start_utc"])) for x in rows
        ]
        frozen = verified(
            ROOT / OUT / "roster.csv",
            "16229aa9bb954a4387d049377464527ecc7a7217481f809745af2ee38d73f834",
        )
        if (
            csv_rows(frozen) != [{k: str(v) for k, v in row.items()} for row in rows]
            or not existing.issubset(keys)
            or len(keys) != 177
        ):
            raise ValueError("Changed roster")
        fetch(
            [k for k in keys if k not in existing],
            ("water_level",),
            ROOT / OUT / "expansion-receipts.csv",
        )
    elif args.output:
        write(args.output, rows)
