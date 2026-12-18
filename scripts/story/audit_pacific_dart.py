"""Audit date-window and historical-position evidence for frozen Pacific DART candidates."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from itertools import pairwise
from math import isfinite
from pathlib import Path
from typing import Any
from zlib import error as ZlibError

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts.story.screen_pacific_archives import BUNDLE, read_rows  # noqa: E402
from scripts.story.screen_pacific_deployments import (  # noqa: E402
    CLASSES,
    INVENTORY,
    INVENTORY_SHA256,
)

BLOCKERS = BUNDLE / "blockers.csv"
DEPLOYMENTS = BUNDLE / "deployments.csv"
DART_CACHE = Path("data/raw/pacific-observations-v1/dart")
DART_RECEIPTS = Path("artifacts/eda/story/pacific-observations-v1/dart-receipts.csv")
INDEX_SHA = "c575eb5785ace6bffd48a26f935e1d9e9ecce390e8f468b09226507aa9cc08f7"
NDBC_URL = "https://www.ndbc.noaa.gov/data/historical/dart/"
type Row = dict[str, str | int | float | bool | None]
type Telemetry = tuple[datetime, str, str, bool]


@dataclass(frozen=True)
class HistoricalDeployment:
    id: str
    group: str
    parent_group: str
    class_name: str
    start: date
    end: date
    lat: float
    lon: float

    def candidate(self) -> dict[str, str]:
        return dict(
            id=self.id,
            group=self.group,
            className=self.class_name,
            start=self.start.isoformat(),
            end=self.end.isoformat(),
            relation="strictly_inside",
        )


def historical_deployment(record: dict[str, Any]) -> HistoricalDeployment:
    start, end = (date.fromisoformat(record[field]) for field in ("start", "end"))
    serial, group, parent = record["id"], record["group"], record["parentGroup"]
    class_name = record["className"]
    if (
        not re.fullmatch(r"[a-zA-Z0-9]+_\d{8}to\d{8}", serial)
        or not serial.endswith(f"_{start:%Y%m%d}to{end:%Y%m%d}")
        or not re.fullmatch(r"\d{5}", group)
        or not re.fullmatch(r"\d{5}", parent)
        or class_name not in CLASSES
        or not start < end
        or (start.isoformat(), end.isoformat()) != (record["start"], record["end"])
    ):
        raise ValueError(f"Unexpected Pacific deployment ID, dates or class: {serial}")
    lat, lon = record["latitude"], record["longitude"]
    if (
        type(lat) not in (float, int)
        or type(lon) not in (float, int)
        or not (-90 <= lat <= 90 and -180 <= lon <= 180)
    ):
        raise ValueError(f"Invalid historical deployment coordinates: {serial}")
    return HistoricalDeployment(serial, group, parent, class_name, start, end, lat, lon)


def load_inventory(root: Path) -> dict[str, HistoricalDeployment]:
    payload = (root / INVENTORY).read_bytes()
    if sha256(payload).hexdigest() != INVENTORY_SHA256:
        raise ValueError("Unexpected Pacific DART inventory SHA-256")
    records: list[dict[str, Any]] = json.loads(payload)["regions"]["Pacific"]["deployments"]
    deployments = [historical_deployment(record) for record in records]
    by_id = {item.id: item for item in deployments}
    if len(by_id) != 368 or len(deployments) != 368:
        raise ValueError("Expected 368 distinct Pacific inventory deployments")
    return by_id


def window_date_fields(origin: datetime, start: date, end: date) -> Row:
    if origin.utcoffset() != timedelta(0):
        raise ValueError("Event origin must be UTC")
    window_start, window_stop = origin - timedelta(hours=6), origin + timedelta(hours=30)
    margin_start = (window_start.date() - start).days
    margin_stop = (end - window_stop.date()).days
    return dict(
        window_start_utc=window_start.isoformat(),
        window_stop_utc=window_stop.isoformat(),
        window_start_utc_day=window_start.date().isoformat(),
        window_stop_utc_day=window_stop.date().isoformat(),
        start_date_margin_days=margin_start,
        stop_date_margin_days=margin_stop,
        origin_strict_inside_inventory_dates=start < origin.date() < end,
        window_date_relation=(
            "crosses_inventory_boundary_date"
            if min(margin_start, margin_stop) < 0
            else "touches_inventory_boundary_date"
            if min(margin_start, margin_stop) == 0
            else "strictly_inside_inventory_dates"
        ),
        interval_scope="UTC endpoint dates compared to date-only inventory; inventory TZ unknown",
    )


def parse_telemetry(payload: bytes, year: int) -> list[Telemetry]:
    """Parse UTC stamps, raw telemetry mode and finite/non-sentinel heights."""
    lines = payload.decode("ascii").splitlines()
    header = lines[0].split() if lines else []
    if header[:1] not in (["#YY"], ["YYYY"]) or header[1:] != [
        "MM",
        "DD",
        "hh",
        "mm",
        "ss",
        "T",
        "HEIGHT",
    ]:
        raise ValueError("Unrecognized NDBC DART telemetry header")
    samples: list[Telemetry] = []
    for number, line in enumerate(lines[1:], start=2):
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split()
        if len(fields) != 8 or not fields[6].isdigit():
            raise ValueError(f"Unexpected telemetry columns/timing mode on line {number}")
        parts = [int(part) for part in fields[:6]]
        if parts[0] != year:
            if parts[0] != year % 100 or len(fields[0]) != 2:
                raise ValueError(f"Unexpected telemetry year on line {number}")
            parts[0] = year
        timestamp = datetime(*parts, tzinfo=UTC)
        mode, height = fields[-2:]
        value = float("nan") if height.upper() == "MM" else float(height)
        samples.append((timestamp, mode, height, isfinite(value) and value != 9999))
    return samples


def summarize_telemetry(samples: Sequence[Telemetry], start: datetime, stop: datetime) -> Row:
    selected = [(t, mode, raw, valid) for t, mode, raw, valid in samples if start <= t < stop]
    stamps = sorted({t for t, _, _, _ in selected})
    valid_stamps = sorted({t for t, _, _, valid in selected if valid})
    modes = Counter(mode for _, mode, _, _ in selected)
    missing = Counter(raw for _, _, raw, valid in selected if not valid)
    deltas = Counter(int((b - a).total_seconds()) for a, b in pairwise(stamps))
    valid_differences = [int((b - a).total_seconds()) for a, b in pairwise(valid_stamps)]
    max_frequency = max(deltas.values(), default=0)
    return dict(
        observation_window_status=(
            "valid_empty_window"
            if not selected
            else "valid_missing_heights_only"
            if not valid_stamps
            else "telemetry_rows_not_deployment_verified"
        ),
        window_rows=len(selected),
        window_unique_timestamps=len(stamps),
        window_duplicate_timestamp_rows=len(selected) - len(stamps),
        window_valid_height_rows=sum(valid for _, _, _, valid in selected),
        window_valid_height_unique_timestamps=len(valid_stamps),
        window_height_9999_rows=sum(
            n for flag, n in missing.items() if flag.upper() != "MM" and float(flag) == 9999
        ),
        window_mode_counts_json=json.dumps(dict(modes), separators=(",", ":"), sort_keys=True),
        window_missing_height_flags_json=json.dumps(
            dict(missing), separators=(",", ":"), sort_keys=True
        ),
        first_window_timestamp_utc=stamps[0].isoformat() if stamps else "",
        last_window_timestamp_utc=stamps[-1].isoformat() if stamps else "",
        window_raw_delta_modes_s=";".join(
            str(k) for k, v in sorted(deltas.items()) if v == max_frequency
        ),
        window_max_raw_timestamp_gap_s=max(deltas, default=None),
        window_max_valid_height_gap_s=max(valid_differences, default=None),
        quality_flag_status="not_present_in_telemetry_header",
    )


def attach_telemetry(root: Path, rows: list[Row]) -> None:
    index = (root / DART_CACHE / "index.html").read_bytes()
    if sha256(index).hexdigest() != INDEX_SHA:
        raise ValueError("Unexpected pinned NDBC historical DART index")
    listed = set(re.findall(rb'href="(\d{5}t\d{4}\.txt\.gz)"', index))
    filenames: dict[str, list[Row]] = defaultdict(list)
    for row in rows:
        year = str(row["origin_utc"])[:4]
        if any(str(row[field])[:4] != year for field in ("window_start_utc", "window_stop_utc")):
            raise ValueError("Frozen viewer window crosses file-year boundary")
        filenames[f"{row['inventory_group']}t{year}.txt.gz"].append(row)
    in_scope = {name for name in filenames if name.encode("ascii") in listed}
    if len(filenames) != 69 or len(in_scope) != 58:
        raise ValueError("Expected 69 station-year candidates, 58 listed in pinned index")
    receipts_path = root / DART_RECEIPTS
    receipts = read_rows(receipts_path, "filename")
    receipt_sha = sha256(receipts_path.read_bytes()).hexdigest()
    empty = dict.fromkeys(summarize_telemetry([], datetime.min, datetime.min), None)
    for name, candidates in sorted(filenames.items()):
        receipt = receipts.get(name, {})
        code, expected = receipt.get("http_status", ""), receipt.get("sha256", "")
        url = NDBC_URL + name
        path = DART_CACHE / name
        samples: list[Telemetry] | None = None
        error = ""
        header = ""
        if receipt.get("url", url) != url:
            raise ValueError(f"Invalid NDBC receipt URL: {name}")
        if name not in in_scope:
            status = "absent_from_pinned_index"
        elif not receipt:
            status = "listed_capture_receipt_unavailable"
        elif code != "200":
            status = "listed_http_capture_failed"
        elif receipt["path"] != str(path):
            raise ValueError(f"Unexpected receipt path: {name}")
        elif not (root / path).is_file():
            status = "listed_receipted_bytes_unavailable"
        else:
            compressed = (root / path).read_bytes()
            if sha256(compressed).hexdigest() != expected:
                raise ValueError(f"Unexpected cached NDBC SHA-256: {name}")
            try:
                decoded = gzip.decompress(compressed)
            except (OSError, EOFError, ZlibError) as exc:
                status, error = "gzip_decode_error", str(exc)
            else:
                try:
                    samples = parse_telemetry(decoded, int(name[6:10]))
                except ValueError as exc:
                    status, error = "telemetry_parse_error", str(exc)
                else:
                    status = "verified_telemetry_file"
                    header = decoded.partition(b"\n")[0].decode("ascii").strip()
        for row in candidates:
            row.update(
                ndbc_station_year_filename=name,
                ndbc_url=url,
                ndbc_index_sha256=INDEX_SHA,
                ndbc_capture_status=status,
                ndbc_http_status=code,
                ndbc_checked_utc=receipt.get("checked_utc", ""),
                ndbc_cache_path=receipt.get("path", ""),
                ndbc_file_sha256=expected,
                ndbc_receipts_sha256=receipt_sha,
                ndbc_capture_error=error,
                ndbc_file_header=header,
                ndbc_file_rows=len(samples) if samples is not None else None,
                telemetry_identity_status=(
                    "wmo_year_only_parent_group_differs"
                    if row["inventory_group"] != row["inventory_parent_group"]
                    else "wmo_year_only_not_deployment_verified"
                ),
            )
            if samples is None:
                row.update(empty)
                row["observation_window_status"] = "not_evaluated_file_unavailable_or_invalid"
            else:
                row.update(
                    summarize_telemetry(
                        samples,
                        datetime.fromisoformat(str(row["window_start_utc"])),
                        datetime.fromisoformat(str(row["window_stop_utc"])),
                    )
                )


def audit(root: Path) -> list[Row]:
    blocker_path, deploy_path = root / BLOCKERS, root / DEPLOYMENTS
    blockers = read_rows(blocker_path, "event_id")
    deployments = read_rows(deploy_path, "event_id")
    if len(blockers) != 41 or blockers.keys() != deployments.keys():
        raise ValueError("Expected the same 41 frozen events in blockers and deployments")
    blocker_sha = sha256(blocker_path.read_bytes()).hexdigest()
    deploy_sha = sha256(deploy_path.read_bytes()).hexdigest()
    inventory = load_inventory(root)
    rows: list[Row] = []
    for event_id, blocker in blockers.items():
        provenance = deployments[event_id]
        strict_count = int(provenance["strict_inside_count"])
        if strict_count != int(blocker["dart_interval_leads"]) or (
            (blocker["origin_utc"], blocker["label"])
            != (provenance["origin_utc"], provenance["label"])
        ):
            raise ValueError(f"Event or date-count mismatch in frozen screens: {event_id}")
        if (
            "no_prior_sources" not in blocker["blockers"].split(";")
            or blocker["model_status"] != "complete"
            or strict_count == 0
        ):
            continue
        if provenance["inventory_sha256"] != INVENTORY_SHA256:
            raise ValueError(f"Mismatch with pinned inventory: {event_id}")
        origin = datetime.fromisoformat(blocker["origin_utc"])
        candidates = sorted(
            (d for d in inventory.values() if d.start < origin.date() < d.end),
            key=lambda d: d.id,
        )
        if len(candidates) != strict_count or [d.candidate() for d in candidates] != json.loads(
            provenance["strict_inside_candidates_json"]
        ):
            raise ValueError(f"Frozen candidate identities/date ranges disagree: {event_id}")
        for d in candidates:
            rows.append(
                dict(
                    event_id=event_id,
                    origin_utc=blocker["origin_utc"],
                    label=blocker["label"],
                    component_scope=provenance["component_scope"],
                    deployment_id=d.id,
                    inventory_group=d.group,
                    inventory_parent_group=d.parent_group,
                    inventory_class_name=d.class_name,
                    inventory_start_date=d.start.isoformat(),
                    inventory_end_date=d.end.isoformat(),
                    historical_lat_deg=d.lat,
                    historical_lon_deg=d.lon,
                    **window_date_fields(origin, d.start, d.end),
                    inventory_path=str(INVENTORY),
                    inventory_sha256=INVENTORY_SHA256,
                    blockers_sha256=blocker_sha,
                    deployments_sha256=deploy_sha,
                    observation_window_status="unverified_no_observation_samples",
                    disposition="Research lead only; no observations, coverage, or signal inferred",
                )
            )
    if (len(rows), len({r["event_id"] for r in rows}), len({r["deployment_id"] for r in rows})) != (
        95,
        13,
        59,
    ):
        raise ValueError("Unexpected candidate scope: expected 95 pairs, 13 events, 59 deployments")
    attach_telemetry(root, rows)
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
