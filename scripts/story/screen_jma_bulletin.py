"""Screen public JMA bulletin records; never equate estimates and observed arrivals."""

import argparse
from collections import Counter
from datetime import UTC, datetime, timedelta, timezone
from io import BytesIO
from itertools import groupby
from pathlib import Path
from zipfile import ZipFile

from scripts.story.audit_pacific_residuals import write_table
from scripts.story.check_coastal_history import distance_km
from scripts.story.extend_dart_inventory import ARCHIVES, BASE
from scripts.story.screen_pacific_archives import read_rows
from scripts.story.screen_pacific_observations import Row, checked_bytes

JST = timezone(timedelta(hours=9))


def origin(line: bytes) -> datetime:
    base = datetime.strptime(line[1:13].decode(), "%Y%m%d%H%M").replace(tzinfo=JST)
    return base.astimezone(UTC) + timedelta(
        milliseconds=int(line[13:17].rstrip().ljust(4, b"0")) * 10
    )


def coordinate(token: bytes) -> float:
    sign = -1 if b"-" in token else 1
    minutes = int(token[-4:].rstrip().ljust(4, b"0")) / 100
    if not 0 <= minutes < 60:
        raise ValueError("Invalid arc minutes")
    return sign * (abs(int(token[:-4].replace(b"-", b" "))) + minutes / 60)


def arrival(t: datetime, observed: bytes) -> tuple[str, datetime | None]:
    if not observed.strip():
        return "blank", None
    if not observed.isdigit():
        return {2: "day", 4: "hour"}.get(len(observed.rstrip()), "partial"), None
    local = t.astimezone(JST)
    for i in range(3):
        date = local + timedelta(days=i)
        if date.day == int(observed[:2]):
            stamp = date.replace(
                hour=int(observed[2:4]), minute=int(observed[4:]), second=0, microsecond=0
            )
            if -60 < (stamp - local).total_seconds() <= 48 * 3600:
                return "minute", stamp.astimezone(UTC)
    return "date_conflict", None


def screen(dest: Path) -> None:
    receipts = read_rows(BASE / "jma-receipts.csv", "filename")
    raw = {k: checked_bytes(Path("."), r["path"], r["sha256"]) for k, r in receipts.items()}
    with ZipFile(BytesIO(raw["dat97_22.zip"])) as archive:
        records = archive.read("dat97_22.txt").splitlines()
    groups = [
        list(group)
        for active, group in groupby(enumerate(records, 1), key=lambda x: x[1][:1] != b"E")
        if active
    ]
    candidates = [
        (i, line, origin(line), group)
        for group in groups
        for i, line in group
        if line.startswith(b"A")
    ]
    events = read_rows(ARCHIVES.parent / "models.csv", "event_id")
    summaries: list[Row] = []
    stations: list[Row] = []
    used: set[int] = set()

    for e, x in events.items():
        t = datetime.fromisoformat(x["origin_utc"])
        point = float(x["longitude"]), float(x["latitude"])
        hits = [
            (i, s, d, rows)
            for i, line, s, rows in candidates
            if abs((s - t).total_seconds()) <= 60
            and (d := distance_km(point, (coordinate(line[32:40]), coordinate(line[21:28]))))
            is not None
            and d <= 100
        ]
        if len(hits) > 1:
            raise ValueError("Ambiguous event association")
        counts: Counter[str] = Counter()
        details: Row = dict(
            source_line=None, jma_origin_utc="", jma_minus_catalog_s=None, distance_km=None
        )
        if hits:
            i, s, d, rows = hits[0]
            if i in used:
                raise ValueError("Reused source")
            used.add(i)
            details.update(
                source_line=i,
                jma_origin_utc=s.isoformat(),
                jma_minus_catalog_s=(s - t).total_seconds(),
                distance_km=round(d, 4),
            )
            for number, line in rows:
                if not line.startswith(b"I"):
                    continue
                observed = line[25:31]
                precision, stamp = arrival(s, observed)
                counts[precision] += 1
                stations.append(
                    dict(
                        event_id=e,
                        source_line=number,
                        station_code=line[1:6].decode(),
                        instrument=line[10:11].decode().strip(),
                        observed_jst_day_hhmm=observed.decode().rstrip(),
                        precision=precision,
                        observed_utc=stamp.isoformat() if stamp else "",
                        reported_travel_hhmm=line[32:36].decode().strip(),
                        use="agency report only; no independent onset review",
                    )
                )
        summaries.append(
            dict(
                event_id=e,
                match="candidate"
                if hits
                else "outside_1997_2022"
                if t.year < 1997 or t.year > 2022
                else "no_match",
                **details,
                instruments=counts.total(),
                minute=counts["minute"],
                hour=counts["hour"],
                day=counts["day"],
                blank=counts["blank"],
                other=counts["partial"] + counts["date_conflict"],
            )
        )
    if len(events) != 41 or len(groups) != 210:
        raise ValueError("Unexpected cohort or bulletin")
    dest.mkdir(exist_ok=True, parents=True)
    write_table(dest / "jma-events.csv", summaries)
    write_table(dest / "jma-reports.csv", stations)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    screen(parser.parse_args().output_dir)
