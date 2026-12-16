"""Check frozen historical clock hypotheses, without promoting samples."""

import argparse
import csv
import json
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from pathlib import Path
from statistics import correlation

from scripts.story.audit_pacific_residuals import write_table
from scripts.story.screen_pacific_observations import SOURCE_MANIFEST, Record, Row, checked_bytes

MANIFEST_SHA = "2fe367fb7de7f23b758bc65477c55d739626e62699fc0fb7fdc74285831868d1"


def dual_clock(line: str) -> datetime:
    epoch, _, printed = line.split()
    stamp = datetime.fromtimestamp(int(epoch), UTC)
    if stamp.strftime("%Y%m%d%H%M") != printed or stamp.second:
        raise ValueError("Honiara sample clocks disagree")
    return stamp


def nearest(samples: list[tuple[datetime, float]]) -> dict[datetime, float]:
    # One closest sample per six-minute slot. Drop ties with competing heights.
    bins: dict[datetime, tuple[float, set[float]]] = {}
    for t, value in samples:
        if abs(value) == 99999.99:
            continue
        day = t.replace(hour=0, minute=0, second=0, microsecond=0)
        slot = day + timedelta(seconds=round((t - day).total_seconds() / 360) * 360)
        diff = abs((slot - t).total_seconds())
        if slot not in bins or diff < bins[slot][0]:
            bins[slot] = (diff, {value})
        elif diff == bins[slot][0]:
            bins[slot][1].add(value)
    return {k: next(iter(values)) for k, (_, values) in bins.items() if len(values) == 1}


def compare(samples: list[tuple[datetime, float]], receipt: dict[str, str]) -> Row:
    raw = checked_bytes(Path("."), receipt["path"], receipt["sha256"])
    payload = json.loads(raw)
    if payload["metadata"]["id"] != receipt["station_id"]:
        raise ValueError("Station mismatch")
    values = {
        datetime.strptime(x["t"], "%Y-%m-%d %H:%M"): float(x["v"])
        for x in payload["data"]
        if x["q"] == "v" and x["f"] == "0,0,0,0" and x["v"]
    }
    result: Row = dict(
        candidate_id=receipt["station_id"],
        candidate_name=payload["metadata"]["name"],
        suspected_fill_rows=sum(abs(v) == 99999.99 for _, v in samples),
    )
    native = nearest(samples)
    for shift, label in [(-1, "minus_day"), (0, "as_read"), (1, "plus_day")]:
        paired = [
            (v, values[t + timedelta(days=shift)])
            for t, v in native.items()
            if t + timedelta(days=shift) in values
        ]
        result[label + "_pairs"] = len(paired)
        result[label + "_r"] = (
            round(correlation([v for v, _ in paired], [h for _, h in paired]), 5)
            if len(paired) >= 60
            else None
        )
    return result


def inspect_candidate(
    name: str, lines: list[str], encoded: bool, receipt: dict[str, str] | None = None
) -> Row:
    target = datetime.strptime(name[4:10], "%j-%y")
    times: list[datetime] = []
    heights: list[float] = []
    for line in lines:
        if line == "\x1a":
            continue
        first, second = line.split()
        if encoded:
            stamp = datetime(1858, 11, 17) + timedelta(milliseconds=int(second) * 10)
        else:
            stamp = datetime(target.year, 1, 1) + timedelta(days=float(first) - 1)
        times.append(stamp)
        heights.append(float(first if encoded else second))
    return dict(
        hypothesis="MJD epoch centiseconds" if encoded else "one-based day of year",
        filename_day=target.date().isoformat(),
        hypothesis_first=times[0].isoformat(),
        hypothesis_last=times[-1].isoformat(),
        samples=len(times),
        nonincreasing_steps=sum(y <= x for x, y in pairwise(times)),
        on_filename_day=sum(x.date() == target.date() for x in times),
        header_date="",
        prior_last_utc="",
        dual_clock_matches=None,
        disposition="hold_missing_convention_zone_units",
        **(compare(list(zip(times, heights, strict=True)), receipt) if receipt else {}),
    )


def inspect(root: Path) -> list[Row]:
    sources: list[Record] = json.loads(checked_bytes(root, str(SOURCE_MANIFEST), MANIFEST_SHA))[
        "sources"
    ]

    def read(row: Record) -> list[str]:
        return (
            checked_bytes(root, row["raw_path"], row["source_sha256"], row["source_bytes"])
            .decode("ascii")
            .splitlines()
        )

    result: list[Row] = []
    with Path("artifacts/eda/story/pacific-evidence-v1/clock-receipts.csv").open() as stream:
        receipts = {(x["event_id"], x["filename"]): x for x in csv.DictReader(stream)}
    for row in sources:
        if (
            row.get("event_id")
            not in {"usc000piqj", "official20010623203314130_33", "official20030925195006360_27"}
            or row["processing_status"] != "retained_unparsed_source"
            or row.get("purpose") != "event_window"
        ):
            continue
        name = Path(row["raw_path"]).name
        lines = read(row)
        if name == "honi_A_2014.104":
            (prior,) = [
                d
                for d in sources
                if d.get("event_id") == row["event_id"]
                and d["raw_path"].endswith("honi_A_2014.103")
            ]
            previous = read(prior)
            times = [dual_clock(line) for line in lines[4:]]
            target = datetime.strptime("2014104", "%Y%j").date()
            if lines[0].split()[:-1] != previous[0].split()[:-1] or lines[1:4] != previous[1:4]:
                raise ValueError("Honiara metadata mismatch")
            detail: Row = dict(
                hypothesis="row epoch and printed UTC",
                filename_day=target.isoformat(),
                hypothesis_first=times[0].isoformat(),
                hypothesis_last=times[-1].isoformat(),
                samples=len(times),
                nonincreasing_steps=sum(y <= x for x, y in pairwise(times)),
                on_filename_day=sum(x.date() == target for x in times),
                header_date=lines[0].split()[-1],
                prior_last_utc=dual_clock(previous[-1]).isoformat(),
                dual_clock_matches=len(times),
                disposition="hold_header_date_conflict",
            )
        else:
            detail = inspect_candidate(
                name,
                lines,
                row["unsupported_format_family"] == "headerless_encoded_clock",
                receipts.pop((row["event_id"], name)),
            )
        result.append(
            dict(
                event_id=row["event_id"],
                filename=name,
                source_id=row["source_id"],
                sha256=row["source_sha256"],
                **detail,
            )
        )
    if len(result) != 18 or receipts:
        raise ValueError("Unexpected archive count")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    write_table(args.output, inspect(args.source_root))
