"""Resolve receipt-bound Pacific DART station-year telemetry without attributing arrivals."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import re
import sys
from bisect import bisect_left
from collections import Counter, defaultdict
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from zlib import error as ZlibError

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts.story.audit_pacific_dart import (  # noqa: E402
    BLOCKERS,
    DART_CACHE,
    DART_RECEIPTS,
    DEPLOYMENTS,
    INDEX_SHA,
    NDBC_URL,
    Row,
    Telemetry,
    load_inventory,
    parse_telemetry,
    window_date_fields,
)
from scripts.story.screen_pacific_archives import read_rows  # noqa: E402
from scripts.story.screen_pacific_deployments import INVENTORY, INVENTORY_SHA256  # noqa: E402

NEW_CACHE = Path("data/raw/pacific-evidence-v1/dart")
NEW_RECEIPTS = Path("artifacts/eda/story/pacific-evidence-v1/dart-receipts.csv")
PRIOR_AUDIT = DART_RECEIPTS.parent / "dart-windows.csv"
type WindowKey = tuple[str, str]


def dump(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def gap_fields(stamps: Sequence[datetime], start: datetime, stop: datetime) -> Row:
    """Return edge distances and maximum interior spacing, not inferred missing bins."""
    steps = Counter((b - a).total_seconds() for a, b in pairwise(stamps))
    frequency = max(steps.values(), default=0)
    return dict(
        usable_leading_s=(stamps[0] - start).total_seconds() if stamps else None,
        usable_trailing_s=(stop - stamps[-1]).total_seconds() if stamps else None,
        usable_max_interior_s=max(steps, default=None),
        usable_interior_delta_modes_s=";".join(
            f"{delta:g}" for delta, count in sorted(steps.items()) if count == frequency
        ),
        usable_first_utc=stamps[0].isoformat() if stamps else "",
        usable_last_utc=stamps[-1].isoformat() if stamps else "",
    )


def summarize_window(samples: Sequence[Telemetry], start: datetime, stop: datetime) -> Row:
    by_time: dict[datetime, Counter[tuple[str, str]]] = defaultdict(Counter)
    height_by_time: dict[datetime, set[Decimal]] = defaultdict(set)
    finite_rows: Counter[str] = Counter()
    missing: Counter[str] = Counter()
    valid_by_mode: dict[str, set[datetime]] = defaultdict(set)
    raw_by_mode: dict[str, set[datetime]] = defaultdict(set)
    raw_rows: Counter[str] = Counter()
    for timestamp, mode, raw_height, finite in samples:
        if not start <= timestamp < stop:
            continue
        by_time[timestamp][mode, raw_height] += 1
        raw_rows[mode] += 1
        raw_by_mode[mode].add(timestamp)
        if finite:
            height_by_time[timestamp].add(Decimal(raw_height))
            finite_rows[mode] += 1
            valid_by_mode[mode].add(timestamp)
        else:
            missing[raw_height] += 1
    conflicts = {t for t, heights in height_by_time.items() if len(heights) > 1}
    cross_modes = {t for t, readings in by_time.items() if len({m for m, _ in readings}) > 1}
    valid_stamps = sorted(height_by_time.keys() - conflicts)
    modes: dict[str, Row] = {}
    for mode in sorted(raw_rows):
        admitted = sorted(valid_by_mode[mode] - conflicts)
        modes[mode] = dict(
            raw_rows=raw_rows[mode],
            distinct_raw_timestamps=len(raw_by_mode[mode]),
            finite_height_rows=finite_rows[mode],
            finite_height_timestamps=len(valid_by_mode[mode]),
            conflicting_timestamps=len(valid_by_mode[mode] & conflicts),
            usable_unambiguous_timestamps=len(admitted),
            **gap_fields(admitted, start, stop),
        )
    n_raw = raw_rows.total()
    return dict(
        window_status=(
            "telemetry_unambiguous_heights_not_deployment_verified"
            if valid_stamps
            else "finite_heights_conflicting_only"
            if conflicts
            else "missing_heights_only"
            if n_raw
            else "valid_file_empty_window"
        ),
        raw_rows=n_raw,
        distinct_raw_timestamps=len(by_time),
        duplicate_timestamp_rows=n_raw - len(by_time),
        duplicate_timestamps=sum(counts.total() > 1 for counts in by_time.values()),
        cross_mode_timestamps=len(cross_modes),
        finite_height_rows=finite_rows.total(),
        finite_height_timestamps=len(height_by_time),
        missing_height_9999_rows=sum(
            count for flag, count in missing.items() if flag.upper() != "MM" and float(flag) == 9999
        ),
        conflicting_height_timestamps=len(conflicts),
        usable_unambiguous_timestamps=len(valid_stamps),
        missing_height_flags_json=dump(dict(missing)),
        mode_stats_json=dump(modes),
        conflicts_json=dump(
            [
                dict(
                    timestamp_utc=t.isoformat(),
                    readings=[
                        (mode, height, n) for (mode, height), n in sorted(by_time[t].items())
                    ],
                )
                for t in sorted(conflicts)
            ]
        ),
        quality_flag_status="not_present_in_telemetry_header",
        **gap_fields(valid_stamps, start, stop),
    )


def all_candidates(root: Path) -> dict[WindowKey, list[Row]]:
    blockers = read_rows(root / BLOCKERS, "event_id")
    deployments = read_rows(root / DEPLOYMENTS, "event_id")
    if len(blockers) != 41 or blockers.keys() != deployments.keys():
        raise ValueError("Expected the same frozen 41 events in blockers and deployments")
    historical = load_inventory(root)
    by_window: dict[WindowKey, list[Row]] = defaultdict(list)
    blocker_sha = sha256((root / BLOCKERS).read_bytes()).hexdigest()
    deployment_sha = sha256((root / DEPLOYMENTS).read_bytes()).hexdigest()
    for event, source in deployments.items():
        blocker = blockers[event]
        if (source["origin_utc"], source["label"], source["strict_inside_count"]) != (
            blocker["origin_utc"],
            blocker["label"],
            blocker["dart_interval_leads"],
        ) or source["inventory_sha256"] != INVENTORY_SHA256:
            raise ValueError(f"Frozen screen or inventory mismatch: {event}")
        origin = datetime.fromisoformat(source["origin_utc"])
        origin_year = str(origin.year)
        selected = sorted(
            (d for d in historical.values() if d.start < origin.date() < d.end),
            key=lambda d: d.id,
        )
        if len(selected) != int(source["strict_inside_count"]) or [
            item.candidate() for item in selected
        ] != json.loads(source["strict_inside_candidates_json"]):
            raise ValueError(f"Frozen strict interval candidates disagree: {event}")
        flags = set(blocker["blockers"].split(";"))
        attribution_holds = ";".join(
            sorted(flags & {"compound_hold", "shared_origin_day", "printed_date"})
        )
        for item in selected:
            interval = window_date_fields(origin, item.start, item.end)
            if any(
                str(interval[key])[:4] != origin_year
                for key in ("window_start_utc", "window_stop_utc")
            ):
                raise ValueError(f"Event window crosses station-year input boundary: {event}")
            name = f"{item.group}t{origin_year}.txt.gz"
            by_window[event, name].append(
                dict(
                    event_id=event,
                    event_origin_utc=source["origin_utc"],
                    label=source["label"],
                    component_scope=source["component_scope"],
                    model_status=blocker["model_status"],
                    blocker_flags=blocker["blockers"],
                    attribution_holds=attribution_holds,
                    deployment_id=item.id,
                    inventory_group=item.group,
                    inventory_parent_group=item.parent_group,
                    group_parent_match=item.group == item.parent_group,
                    inventory_class_name=item.class_name,
                    inventory_start_date=item.start.isoformat(),
                    inventory_end_date=item.end.isoformat(),
                    historical_lat_deg=item.lat,
                    historical_lon_deg=item.lon,
                    **interval,
                    inventory_path=str(INVENTORY),
                    inventory_sha256=INVENTORY_SHA256,
                    blockers_sha256=blocker_sha,
                    deployments_sha256=deployment_sha,
                    station_year_filename=name,
                    event_file_window_key=f"{event}|{name}",
                    interpretation="WMO-year telemetry; deployment, signal, and arrival unverified",
                )
            )
    if (
        sum(map(len, by_window.values())),
        len(by_window),
        len({name for _, name in by_window}),
    ) != (
        891,
        885,
        368,
    ):
        raise ValueError("Unexpected frozen scope: expected 891 pairs, 885 event-file, 368 files")
    return by_window


def parse_station_year(
    payload: bytes, expected_year: int
) -> tuple[list[Telemetry], dict[int, int]]:
    try:
        return parse_telemetry(payload, expected_year), {}
    except ValueError as exc:
        if not str(exc).startswith("Unexpected telemetry year"):
            raise
    # Some named year files contain another year's full-year timestamps. Audit them as
    # written, but do not use them as observations from the file's advertised year.
    header, _, body = payload.partition(b"\n")
    section: dict[int, list[bytes]] = defaultdict(list)
    for line in body.splitlines():
        if not line.strip() or line.startswith(b"#"):
            continue
        token = line.split(maxsplit=1)[0]
        intended_year = int(token)
        if len(token) == 2 and intended_year == expected_year % 100:
            intended_year = expected_year
        elif len(token) != 4:
            raise ValueError("Cannot interpret off-year telemetry timestamp")
        section[intended_year].append(line)
    kept: list[Telemetry] = []
    off_year: dict[int, int] = {}
    for year, lines in section.items():
        parsed = parse_telemetry(b"\n".join([header, *lines]), year)
        if year == expected_year:
            kept = parsed
        else:
            off_year[year] = len(parsed)
    return kept, off_year


def parse_capture(
    root: Path, cache: Path, filename: str, receipt: dict[str, str]
) -> tuple[str, str, list[Telemetry] | None, dict[int, int]]:
    if not receipt:
        return "listed_no_receipt", "", None, {}
    if receipt["url"] != NDBC_URL + filename:
        raise ValueError(f"Unexpected NDBC receipt URL: {filename}")
    if receipt["http_status"] != "200":
        return "http_capture_failed", "", None, {}
    relative = cache / filename
    path = root / relative
    if receipt["path"] != str(relative) or path.resolve() != root.resolve() / relative:
        raise ValueError(f"Unexpected captured archive path: {filename}")
    if not path.is_file():
        return "receipted_bytes_unavailable", "", None, {}
    content = path.read_bytes()
    if sha256(content).hexdigest() != receipt["sha256"]:
        raise ValueError(f"NDBC cached SHA-256 mismatch: {filename}")
    try:
        payload = gzip.decompress(content)
    except (OSError, EOFError, ZlibError) as exc:
        return "gzip_decode_error", str(exc), None, {}
    try:
        samples, off_year = parse_station_year(payload, int(filename[6:10]))
    except ValueError as exc:
        return "telemetry_parse_error", str(exc), None, {}
    return "verified_telemetry_file", "", sorted(samples), off_year


def check_prior(root: Path, windows: dict[WindowKey, list[Row]]) -> str:
    path = root / PRIOR_AUDIT
    with path.open(encoding="utf-8", newline="") as handle:
        prior = list(csv.DictReader(handle))
    identities = {(r["event_id"], r["deployment_id"]) for r in prior}
    if len(prior) != 95 or len(identities) != 95:
        raise ValueError("Expected 95 distinct prior event/deployment checks")
    for previous in prior:
        candidates = windows[previous["event_id"], previous["ndbc_station_year_filename"]]
        row = next(c for c in candidates if c["deployment_id"] == previous["deployment_id"])
        for key in (
            "inventory_start_date",
            "inventory_end_date",
            "inventory_class_name",
            "historical_lat_deg",
            "historical_lon_deg",
            "window_start_utc",
            "window_stop_utc",
            "window_date_relation",
            "inventory_group",
            "inventory_parent_group",
            "inventory_sha256",
        ):
            if str(row[key]) != previous[key]:
                raise ValueError(f"Prior audit disagrees: {row['event_file_window_key']}: {key}")
        row.update(
            in_prior_95_audit=True,
            prior_raw_rows=previous["window_rows"],
            prior_finite_rows=previous["window_valid_height_rows"],
            prior_file_sha256=previous["ndbc_file_sha256"],
        )
    return sha256(path.read_bytes()).hexdigest()


def audit(root: Path, *, prior_only: bool = False) -> list[Row]:
    windows = all_candidates(root)
    prior_sha = check_prior(root, windows)
    index = (root / DART_CACHE / "index.html").read_bytes()
    if sha256(index).hexdigest() != INDEX_SHA:
        raise ValueError("Unexpected historical NDBC index SHA-256")
    filenames: dict[str, list[WindowKey]] = defaultdict(list)
    for key in windows:
        filenames[key[1]].append(key)
    listed = {
        name.decode("ascii") for name in re.findall(rb'href="(\d{5}t\d{4}\.txt\.gz)"', index)
    } & filenames.keys()
    old = read_rows(root / DART_RECEIPTS, "filename")
    new = {} if prior_only else read_rows(root / NEW_RECEIPTS, "filename")
    if len(old) != 58 or not old.keys() <= listed or old.keys() & new.keys():
        raise ValueError("Unexpected old receipts or overlap with new captures")
    if not prior_only and (len(new) != 283 or old.keys() | new.keys() != listed):
        raise ValueError("Include exactly the 283 new listed station-year receipts")
    old_receipt_sha = sha256((root / DART_RECEIPTS).read_bytes()).hexdigest()
    new_receipt_sha = "" if prior_only else sha256((root / NEW_RECEIPTS).read_bytes()).hexdigest()
    template = dict.fromkeys(summarize_window([], datetime.min, datetime.min), None)
    rows: list[Row] = []
    for name, keys in sorted(filenames.items()):
        old_source = name in old
        receipt = (old if old_source else new).get(name, {})
        if name in listed:
            status, error, samples, off_year = parse_capture(
                root, DART_CACHE if old_source else NEW_CACHE, name, receipt
            )
        else:
            status, error, samples, off_year = "absent_from_pinned_index", "", None, {}
        timestamps = [sample[0] for sample in samples] if samples is not None else []
        bounds = {
            key: (
                datetime.fromisoformat(str(windows[key][0]["window_start_utc"])),
                datetime.fromisoformat(str(windows[key][0]["window_stop_utc"])),
            )
            for key in keys
        }
        for key in keys:
            start, stop = bounds[key]
            overlapping = [
                other[0]
                for other, (begin, end) in bounds.items()
                if other != key and max(start, begin) < min(stop, end)
            ]
            same_day = [
                other
                for other in overlapping
                if str(windows[other, name][0]["event_origin_utc"])[:10]
                == str(windows[key][0]["event_origin_utc"])[:10]
            ]
            if samples is None:
                summary: Row = {
                    **template,
                    "window_status": "not_evaluated_file_unavailable_or_invalid",
                }
            else:
                section = samples[bisect_left(timestamps, start) : bisect_left(timestamps, stop)]
                summary = summarize_window(section, start, stop)
            for i, candidate in enumerate(windows[key]):
                prior_check = bool(candidate.get("in_prior_95_audit"))
                if prior_check and candidate["prior_file_sha256"] != receipt.get("sha256", ""):
                    raise ValueError(f"Prior file receipt changed: {key}")
                if prior_check:
                    for current_key, prior_key in (
                        ("raw_rows", "prior_raw_rows"),
                        ("finite_height_rows", "prior_finite_rows"),
                    ):
                        count = summary[current_key]
                        if ("" if count is None else str(count)) != candidate[prior_key]:
                            raise ValueError(f"Prior count changed: {key}: {current_key}")
                row = {k: v for k, v in candidate.items() if not k.startswith("prior_")}
                row.update(
                    in_prior_95_audit=prior_check,
                    prior_audit_sha256=prior_sha,
                    event_file_candidate_count=len(windows[key]),
                    canonical_event_file_row=i == 0,
                    overlapping_event_ids=";".join(sorted(overlapping)),
                    same_utc_day_overlapping_event_ids=";".join(sorted(same_day)),
                    station_year_url=NDBC_URL + name,
                    listed_in_pinned_index=name in listed,
                    ndbc_index_sha256=INDEX_SHA,
                    capture_status=status,
                    capture_error=error,
                    capture_path=receipt.get("path", ""),
                    capture_sha256=receipt.get("sha256", ""),
                    capture_http_status=receipt.get("http_status", ""),
                    capture_checked_utc=receipt.get("checked_utc", ""),
                    file_off_year_rows_json=dump(off_year) if samples is not None else "",
                    prior_receipts_sha256=old_receipt_sha,
                    new_receipts_sha256=new_receipt_sha,
                    gap_scope="Spacing of unambiguous heights; no inferred cadence or coverage",
                    **summary,
                )
                rows.append(row)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--prior-only", action="store_true", help="Verify with only the 58 prior files"
    )
    args = parser.parse_args()
    rows = audit(ROOT, prior_only=args.prior_only)
    with args.output.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
