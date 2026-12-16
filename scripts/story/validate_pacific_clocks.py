"""Independently reconcile JMA report clocks without interpreting them as picks."""

import argparse
import csv
import hashlib
import io
import json
import math
from collections import Counter
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from zipfile import ZipFile

RUN = Path("artifacts/logs/runs/2026-12-16__2021__pacific-evidence__6020818")
EVIDENCE = Path("artifacts/eda/story/pacific-evidence-v1")
SCOPE = Path("artifacts/eda/story/pacific-coverage-v1")
OUTPUT = Path("artifacts/eda/story/pacific-validation-v1")
RAW_ARCHIVE = Path("data/raw/pacific-evidence-v1/jma/dat97_22.zip")
OUTPUTS_SHA = "d703079775a8c820feda1dbddad84959fdc33d93b945f4c701b633cf8b5b6c31"
INPUTS_SHA = "fcd7f7fb340417da5141d14577d5ee8f47200f72a006209c7812b3c6456f7353"
JST = timezone(timedelta(hours=9))
HOURS = 30
PRECISIONS = ("minute", "hour", "day", "blank")

type Row = dict[str, str]
type OutputRow = dict[str, str | int | float | None]
type NativeRows = list[tuple[int, bytes]]
type NativeGroup = tuple[NativeRows, NativeRows]


def checked(path: Path, expected: str) -> bytes:
    """Read only content matching the pinned SHA-256."""
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != expected:
        raise ValueError(f"SHA-256 disagreement: {path}")
    return content


def indexed(data: bytes, key: str) -> dict[str, Row]:
    """Read a CSV without dropping repeated or empty identities."""
    result: dict[str, Row] = {}
    for row in csv.DictReader(io.StringIO(data.decode("utf-8"), newline="")):
        identity = row[key]
        if not identity or identity in result:
            raise ValueError(f"Empty or duplicate {key}: {identity!r}")
        result[identity] = row
    return result


def groups(data: bytes) -> list[NativeGroup]:
    """Read the fixed-width records as bytes, grouped by T header and E terminator."""
    result: list[NativeGroup] = []
    active: NativeGroup | None = None
    with ZipFile(io.BytesIO(data)) as archive:
        records = archive.read("dat97_22.txt").splitlines()
    for number, line in enumerate(records, 1):
        record = line[:1]
        if record == b"T" and active is None:
            active = ([], [])
        elif record == b"E" and active is not None:
            result.append(active)
            active = None
        elif record in (b"A", b"I") and active is not None:
            # Some recent instruments omit trailing fields, not the clock columns.
            if len(line) < (40 if record == b"A" else 36):
                raise ValueError(f"Truncated native clock fields at line {number}")
            active[0 if record == b"A" else 1].append((number, line))
        elif record == b"C":
            # The bulletin also places standalone editorial comments between groups.
            continue
        elif record not in (b"F", b"S") or active is None:
            raise ValueError(f"Unexpected native record {record!r} at line {number}")
    if active is not None or len(result) != 210:
        raise ValueError("Unexpected native bulletin group count")
    return result


def origin_utc(line: bytes) -> datetime:
    """Decode the native hypocenter timestamp at columns 2–17."""
    value = line[1:17].decode("ascii")
    local = datetime.strptime(value[:12], "%Y%m%d%H%M").replace(tzinfo=JST)
    # Seconds have an implied decimal point and can lack a trailing zero.
    seconds, fraction = value[12:14], value[14:].rstrip()
    return local.replace(second=int(seconds), microsecond=int(fraction.ljust(6, "0"))).astimezone(
        UTC
    )


def degrees(field: bytes) -> float:
    """Convert signed degrees and hundredths of arcminutes, including negative zero."""
    whole = field[:-4].decode("ascii").strip()
    arcminutes = int(field[-4:].rstrip().ljust(4, b"0")) / 100
    if not 0 <= arcminutes < 60:
        raise ValueError(f"Invalid arcminutes: {field!r}")
    magnitude = int(whole.lstrip("-").strip()) + arcminutes / 60
    return -magnitude if whole.startswith("-") else magnitude


def distance_km(lat: float, lon: float, ref_lat: float, ref_lon: float) -> float:
    """Measure central angle via unit-vector chord on the 6371 km sphere."""
    a, b, c, d = map(math.radians, (lat, lon, ref_lat, ref_lon))
    chord = math.dist(
        (math.cos(a) * math.cos(b), math.cos(a) * math.sin(b), math.sin(a)),
        (math.cos(c) * math.cos(d), math.cos(c) * math.sin(d), math.sin(c)),
    )
    return 2 * 6371 * math.asin(min(1, chord / 2))


def observed_time(origin: datetime, observed: str) -> tuple[str, datetime | None]:
    """Find the reported day within the origin's JST day and next two days."""
    token = observed.rstrip()
    if not token:
        return "blank", None
    if not token.isdecimal() or len(token) not in (2, 4, 6):
        return "partial", None
    day = int(token[:2])
    hour = int(token[2:4]) if len(token) >= 4 else 0
    minute = int(token[4:6]) if len(token) == 6 else 0
    if not (1 <= day <= 31 and 0 <= hour < 24 and 0 <= minute < 60):
        return "partial", None
    if len(token) < 6:
        return ("day" if len(token) == 2 else "hour"), None
    origin_local = origin.astimezone(JST)
    for offset in (0, 1, 2):
        date = origin_local.date() + timedelta(days=offset)
        if date.day == day:
            return "minute", datetime(
                date.year, date.month, day, hour, minute, tzinfo=JST
            ).astimezone(UTC)
    return "date_conflict", None


def clock(
    origin: datetime, precision: str, observed: datetime | None, travel: str
) -> tuple[float | None, float | None, str, int | None]:
    """Account for the report and floor only its eligible exact elapsed clock."""
    if precision != "minute" or observed is None:
        return None, None, precision, None
    elapsed = observed - origin
    seconds = elapsed.total_seconds()
    if not travel:
        return seconds, None, "missing_travel", None
    if len(travel) != 4 or not travel.isdecimal() or int(travel[2:]) >= 60:
        return seconds, None, "invalid_travel", None
    residual = elapsed - timedelta(hours=int(travel[:2]), minutes=int(travel[2:]))
    if abs(residual) > timedelta(seconds=60):
        return seconds, residual.total_seconds(), "travel_discrepancy", None
    if not timedelta(0) <= elapsed < timedelta(hours=HOURS):
        return seconds, residual.total_seconds(), "outside_window", None
    return seconds, residual.total_seconds(), "binned", elapsed // timedelta(hours=1)


def compare(actual: Row, native: OutputRow, context: str) -> None:
    """Fail on mismatches rather than silently changing a frozen input."""
    for key, expected in native.items():
        if actual.get(key) != str(expected):
            raise ValueError(f"{context}: {key} is {actual.get(key)!r}, expected {expected!r}")


def write_table(path: Path, rows: list[OutputRow]) -> None:
    """Write deterministic CSV with stable input and field order."""
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def validate(root: Path, dest: Path) -> None:
    """Verify the pinned cohort, then reconcile all scoped native JMA evidence."""
    outputs = json.loads(checked(root / RUN / "outputs.json", OUTPUTS_SHA))
    inputs = json.loads(checked(root / RUN / "inputs.json", INPUTS_SHA))

    def load(path: Path, key: str) -> dict[str, Row]:
        return indexed(checked(root / path, (outputs | inputs)[path.as_posix()]), key)

    cohort = load(SCOPE / "blockers.csv", "event_id")
    models = load(SCOPE / "models.csv", "event_id")
    events = load(EVIDENCE / "events.csv", "event_id")
    summaries = load(EVIDENCE / "jma-events.csv", "event_id")
    reports = load(EVIDENCE / "jma-reports.csv", "source_line")
    receipts = load(EVIDENCE / "jma-receipts.csv", "filename")
    if len(cohort) != 41 or not (
        cohort.keys() == models.keys() == events.keys() == summaries.keys()
    ):
        raise ValueError("Unexpected scoped event IDs")
    receipt = receipts[RAW_ARCHIVE.name]
    if receipt["path"] != RAW_ARCHIVE.as_posix() or receipt["http_status"] != "200":
        raise ValueError("Unexpected native archive receipt")
    native_groups = groups(checked(root / RAW_ARCHIVE, receipt["sha256"]))
    candidates = [
        (number, line, origin_utc(line), instruments)
        for origins, instruments in native_groups
        for number, line in origins
    ]
    clocks: list[OutputRow] = []
    results: list[OutputRow] = []
    used_origins: set[int] = set()
    used_instruments: set[int] = set()
    for event_id, roster in cohort.items():
        model = models[event_id]
        summary = summaries[event_id]
        catalog = datetime.fromisoformat(roster["origin_utc"])
        if any(
            datetime.fromisoformat(row["origin_utc"]) != catalog
            for row in (model, events[event_id])
        ):
            raise ValueError(f"Catalog origin disagreement: {event_id}")
        matches: list[tuple[int, datetime, NativeRows, float, float]] = []
        for number, line, origin, native_reports in candidates:
            offset = (origin - catalog).total_seconds()
            if abs(offset) <= 60:
                distance = distance_km(
                    float(model["latitude"]),
                    float(model["longitude"]),
                    degrees(line[21:28]),
                    degrees(line[32:40]),
                )
                if distance <= 100:
                    matches.append((number, origin, native_reports, offset, distance))
        if len(matches) > 1:
            raise ValueError(f"Ambiguous native event: {event_id}")
        bins = [0] * HOURS
        counts: Counter[str] = Counter()
        match = "no_match" if 1997 <= catalog.year <= 2022 else "outside_1997_2022"
        match_fields: OutputRow = dict(
            source_line="", jma_origin_utc="", jma_minus_catalog_s="", distance_km=""
        )
        if matches:
            number, origin, native_reports, offset, distance = matches[0]
            if number in used_origins:
                raise ValueError(f"Reused native origin line: {number}")
            used_origins.add(number)
            match = "candidate"
            match_fields = dict(
                source_line=number,
                jma_origin_utc=origin.isoformat(),
                jma_minus_catalog_s=offset,
                distance_km=round(distance, 4),
            )
            identities: set[tuple[str, str]] = set()
            for number, line in native_reports:
                station = line[1:6].decode("ascii")
                instrument = line[10:11].decode("ascii").strip()
                if (
                    not station.isdecimal()
                    or (station, instrument) in identities
                    or number in used_instruments
                ):
                    raise ValueError(
                        f"Invalid or duplicate instrument identity: {event_id}, line {number}"
                    )
                identities.add((station, instrument))
                used_instruments.add(number)
                observed = line[25:31].decode("ascii")
                travel = line[32:36].decode("ascii").strip()
                precision, stamp = observed_time(origin, observed)
                fields: OutputRow = dict(
                    event_id=event_id,
                    source_line=number,
                    station_code=station,
                    instrument=instrument,
                    observed_jst_day_hhmm=observed.rstrip(),
                    precision=precision,
                    observed_utc=stamp.isoformat() if stamp else "",
                    reported_travel_hhmm=travel,
                )
                compare(reports.get(str(number), {}), fields, f"native instrument line {number}")
                counts[precision] += 1
                elapsed, residual, status, hour = clock(origin, precision, stamp, travel)
                if hour is not None:
                    bins[hour] += 1
                clocks.append(
                    dict(
                        **fields,
                        jma_origin_utc=origin.isoformat(),
                        elapsed_seconds=elapsed,
                        residual_seconds=residual,
                        status=status,
                        hour_bin=hour,
                    )
                )
        precision_fields = {name: counts[name] for name in PRECISIONS}
        other = counts.total() - sum(precision_fields.values())
        compare(
            summary,
            dict(
                match=match,
                **match_fields,
                instruments=counts.total(),
                **precision_fields,
                other=other,
            ),
            event_id,
        )
        compare(events[event_id], dict(jma_match=match, jma_minute=counts["minute"]), event_id)
        results.append(
            dict(
                event_id=event_id,
                match=match,
                jma_origin_utc=match_fields["jma_origin_utc"],
                instruments=counts.total(),
                **precision_fields,
                other=other,
                excluded=counts.total() - sum(bins),
                binned=sum(bins),
                bins_json=json.dumps(bins, separators=(",", ":")),
            )
        )
    if {str(i) for i in used_instruments} != reports.keys():
        raise ValueError("Native instrument line roster differs from frozen report table")
    dest.mkdir(exist_ok=True, parents=True)
    write_table(dest / "events.csv", results)
    write_table(dest / "clocks.csv", clocks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    validate(Path("."), parser.parse_args().output_dir)
