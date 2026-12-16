"""Inspect legacy PMEL records without assigning arrivals or replacing the catalog."""

import argparse
import gzip
import math
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

from scripts.story.audit_pacific_residuals import write_table
from scripts.story.extend_dart_inventory import ARCHIVES, BASE
from scripts.story.screen_pacific_archives import read_rows
from scripts.story.screen_pacific_observations import Row, checked_bytes

EVENTS = {"t19960610": "usp0007jcu", "t19980717": "usp0008rpa", "t19991206": "usp0009j4n"}


def anchored(lines: list[bytes]) -> tuple[list[datetime], int, int]:
    """Accept only rows within the same hour after a dated on-hour anchor."""
    times: list[datetime] = []
    anchor: datetime | None = None
    bad = undated = 0
    for line in lines:
        if not line.strip():
            continue
        fields = line.split()
        try:
            h, m = int(fields[0]), int(fields[1])
            if not (
                0 <= h < 24
                and 0 <= m < 60
                and math.isfinite(float(fields[2]))
                and len(fields) in (3, 4)
            ):
                raise ValueError
            if m == 0 or (anchor and anchor.hour != h):
                anchor = None
            if len(fields) == 4:
                if m != 0:
                    raise ValueError
                anchor = datetime.strptime(fields[3].decode("ascii"), "%m/%d/%Y").replace(
                    hour=h, tzinfo=UTC
                )
        except (IndexError, ValueError):
            bad += 1
            anchor = None
            continue
        if anchor is None:
            undated += 1
        else:
            times.append(anchor.replace(minute=m))
    if times != sorted(set(times)):
        raise ValueError("Nonmonotonic NTF time")
    return times, bad, undated


def packed(lines: list[bytes]) -> tuple[list[datetime], int, int]:
    shape = re.search(rb"dt=\s*(\d+)s\s+n=\s*(\d+)", lines[0])
    clock = re.search(rb"TSTART=\s*([\d.]+) days = (.{19})\s+UTC\s+\[m\]=data/1000", lines[1])
    if not shape or not clock:
        raise ValueError("Unsupported PMEL header")
    step, count = map(int, shape.groups())
    first = datetime.strptime(clock[2].decode(), "%Y/%m/%d %H:%M:%S").replace(tzinfo=UTC)
    doy = first.replace(month=1, day=1, hour=0, minute=0, second=0) + timedelta(
        days=float(clock[1]) - 1
    )
    if abs((first - doy).total_seconds()) > 1 or step <= 0:
        raise ValueError("Inconsistent clock")
    flag = re.search(rb"missing value flag\s*=\s*(-?\d+)", lines[3])
    values = list(map(int, b" ".join(lines[5:]).split()))
    if len(values) != count:
        raise ValueError("Header count differs from payload")
    times = [
        first + timedelta(seconds=i * step)
        for i, v in enumerate(values)
        if not flag or v != int(flag[1])
    ]
    return times, count - len(times), step


def screen() -> list[Row]:
    events = read_rows(ARCHIVES, "event_id")
    receipts = read_rows(BASE / "pmel-receipts.csv", "item")
    result: list[Row] = []
    for name, row in receipts.items():
        if row["http_status"] != "200":
            continue
        payload = checked_bytes(Path("."), row["path"], row["sha256"])
        if name.endswith("AAREADME.txt") and b"26 NOVEMBER 1999 VANUATU" not in payload:
            raise ValueError("Unconfirmed Vanuatu directory date")
        if not name.endswith(".gz"):
            continue
        e = EVENTS[name[:9]]
        origin = datetime.fromisoformat(events[e]["origin_utc"])
        start, stop = origin - timedelta(hours=6), origin + timedelta(hours=30)
        lines = gzip.decompress(payload).splitlines()
        missing = bad = unanchored = 0
        if name.endswith(".dat.gz"):
            times, missing, step = packed(lines)
            note = lines[4].decode().strip()
        else:
            times, bad, unanchored = anchored(lines)
            step = 60
            note = "raw NTF; no calendar anchor" if not times else "raw NTF; dated hours only"
        window = [t for t in times if start <= t < stop]
        result.append(
            dict(
                event_id=e,
                item=name,
                sha256=row["sha256"],
                cadence_s=step,
                window_start_utc=start.isoformat(),
                window_stop_utc=stop.isoformat(),
                dated_numeric_rows=len(times),
                file_flagged_missing=missing,
                file_malformed=bad,
                file_without_anchor=unanchored,
                window_numeric=len(window),
                expected_slots=129600 // step,
                window_first_utc=window[0].isoformat() if window else "",
                window_last_utc=window[-1].isoformat() if window else "",
                note=note,
                decision="historical support only; attribution and arrival unverified",
            )
        )
    if len(result) != 24:
        raise ValueError("Incomplete legacy screen")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    write_table(parser.parse_args().output, screen())
