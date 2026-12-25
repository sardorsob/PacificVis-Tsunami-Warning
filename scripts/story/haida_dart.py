"""Offline Haida Gwaii DART coverage and source-use screen, without arrival inference."""

import argparse
import csv
import gzip
import json
from collections import Counter, defaultdict
from collections.abc import Sequence
from datetime import datetime, timedelta
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
from typing import Any

from scripts.story.audit_pacific_dart import (
    INDEX_SHA,
    INVENTORY_SHA256,
    NDBC_URL,
    HistoricalDeployment,
    Telemetry,
    historical_deployment,
    parse_telemetry,
)
from scripts.story.grid_scenarios import CATALOG, INPUTS
from scripts.story.offshore_observations import distance
from scripts.story.preview_tsusy import verified
from scripts.story.regional_dart import OUT as REGIONAL
from scripts.story.regional_dart import RAW
from scripts.story.retain_travel import ROOT, STORY, digest

OUT = STORY / "haida-dart-v1"
ARCHIVE = ROOT / "data/raw/tocopilla-long-v1/dart_inventory.json"
RECEIPT = REGIONAL / "receipt.json"
SCREEN = STORY / "offshore-observations-v1/events.csv"
PILOT = STORY / "sift-wave-v1/haida.json"
STATIONS = ("46404", "46419")
PRE = timedelta(hours=1)
POST = timedelta(minutes=90)
CADENCE = {"1": 900, "2": 60, "3": 15}
type Data = dict[str, Any]
type Summary = dict[str, str | int | float | None]
RECEIPT_PIN = "7d55f50efad1fb68d06a180b9f48d28101d2a1c017233c1f84da8493bcee1ace"
SCREEN_PIN = "764b643c51fe956079a8e34f44cb991284c1f9ba693ac2a0305d8441457bc74b"
PILOT_PIN = "fe31c425b683f4e756947449ca00b512d15b12e31eb116ba69765dc8f29e5865"


def slots(start: datetime, stop: datetime, period: int) -> list[datetime]:
    """Use UTC phase, retaining rather than rounding fractional event times."""
    if start.utcoffset() != timedelta(0) or stop.utcoffset() != timedelta(0) or start >= stop:
        raise ValueError("Require ordered UTC times")
    mid = start.replace(hour=0, minute=0, second=0, microsecond=0)
    step = timedelta(seconds=period)
    first = mid + ((start - mid) // step) * step
    if first < start:
        first += step
    result: list[datetime] = []
    while first < stop:
        result.append(first)
        first += step
    return result


def deployments(
    records: list[Data], origin: datetime, bounds: list[float]
) -> dict[str, HistoricalDeployment]:
    """Require unique in-domain historical positions spanning both endpoint dates."""
    west, east, south, north = bounds
    found: dict[str, HistoricalDeployment] = {}
    for record in records:
        d = historical_deployment(record)
        if not (d.start < (origin - PRE).date() and (origin + POST).date() < d.end):
            continue
        if not (west < d.lon % 360 < east and south < d.lat < north):
            continue
        if d.group in found or d.group != d.parent_group:
            raise ValueError("Ambiguous deployment")
        found[d.group] = d
    if set(found) != set(STATIONS):
        raise ValueError("Changed deployment cohort")
    return found


def summarize(
    samples: Sequence[Telemetry], station: str, mode: str, start: datetime, stop: datetime
) -> Summary:
    """Screen each mode independently, excluding within-type duplicate timestamps."""
    period = CADENCE[mode]
    window = [(t, ok) for t, m, _, ok in samples if m == mode and start <= t < stop]
    counts = Counter(t for t, _ in window)
    numeric = sorted(t for t, valid in window if valid and counts[t] == 1)
    expected = set(slots(start, stop, period))
    steps = [int((b - a).total_seconds()) for a, b in pairwise(numeric)]
    return dict(
        station=station,
        mode=mode,
        nominal_s=period,
        start_utc=start.isoformat(),
        stop_utc_exclusive=stop.isoformat(),
        if_continuous=len(expected),
        rows=len(window),
        duplicate_excess=len(window) - len(counts),
        missing_flags=sum(not ok for _, ok in window),
        unique_numeric=len(numeric),
        absent_slots=len(expected - counts.keys()),
        off_phase=sum(t not in expected for t, _ in window),
        first_utc=numeric[0].isoformat() if numeric else None,
        last_utc=numeric[-1].isoformat() if numeric else None,
        max_internal_step_s=max(steps, default=None),
        internal_gaps=sum(s > period for s in steps),
        leading_gap_s=round((numeric[0] - start).total_seconds(), 3) if numeric else None,
        trailing_gap_s=round((stop - numeric[-1]).total_seconds(), 3) if numeric else None,
    )


def overlap(samples: Sequence[Telemetry]) -> Data:
    """Compare concurrent numeric rows at their recorded precision. Do not splice."""
    groups: dict[datetime, dict[str, Decimal]] = defaultdict(dict)
    for t, mode, value, valid in samples:
        if mode not in CADENCE or mode in groups[t]:
            raise ValueError("Unexpected mode or duplicate within mode")
        groups[t][mode] = Decimal(value) if valid else Decimal("NaN")
    result: Data = {}
    for first, second in (("1", "2"), ("2", "3"), ("1", "3")):
        pairs = [(x[first], x[second]) for x in groups.values() if first in x and second in x]
        diffs = [abs(a - b) for a, b in pairs if a.is_finite() and b.is_finite()]
        result[f"{first}_vs_{second}"] = dict(
            shared_utc=len(pairs),
            numeric_pairs=len(diffs),
            disagree=sum(delta != 0 for delta in diffs),
            max_abs_difference_m=str(max(diffs)) if diffs else None,
        )
    return result


def audit() -> tuple[list[Summary], Data]:
    """Read the historical catalog and study limits before identifying station-years."""
    screen = csv.DictReader(verified(SCREEN, SCREEN_PIN).decode().splitlines())
    (event,) = [r for r in screen if r["case"] == "haida"]
    catalog: list[Data] = json.loads(verified(CATALOG, INPUTS[CATALOG]))["events"]
    (quake,) = [r for r in catalog if r["event_id"] == event["event_id"]]
    origin = datetime.fromisoformat(quake["origin_time_utc"])
    pilot = json.loads(verified(PILOT, PILOT_PIN))
    bounds: list[float] = pilot["bounds_deg_e_n"]
    probes: list[tuple[float, float]] = [tuple(p) for p in json.loads(event["probes_e_n"])]
    if (
        event["origin_utc"] != quake["origin_time_utc"]
        or origin.utcoffset() != timedelta(0)
        or event["source_fitting"] != "46419"
        or json.loads(event["bounds_e_n"]) != bounds
        or event["last_sample_s"] != "1440"
        or len(probes) != 3
    ):
        raise ValueError("Catalog clock, pilot or fitting roster changed")
    inventory = json.loads(verified(ARCHIVE, INVENTORY_SHA256))["regions"]["Pacific"]["deployments"]
    candidates = deployments(inventory, origin, bounds)
    receipt = json.loads(verified(RECEIPT, RECEIPT_PIN))
    index = verified(RAW / "index.html", INDEX_SHA)
    rows: list[Summary] = []
    stations: Data = {}
    for station, d in sorted(candidates.items()):
        name = f"{station}t{origin.year}.txt.gz"
        if receipt["base"] != NDBC_URL or f'href="{name}"'.encode() not in index:
            raise ValueError("Unregistered annual telemetry")
        pin = receipt["sha256"][name]
        data = gzip.decompress(verified(RAW / name, pin))
        if data.splitlines()[1].split() != b"#yr mo dy hr mn s - m".split():
            raise ValueError("Unexpected height units")
        annual = parse_telemetry(data, origin.year)
        if any(b[0] < a[0] for a, b in pairwise(annual)):
            raise ValueError("Nonmonotonic annual timestamps")
        window = [s for s in annual if origin - PRE <= s[0] < origin + POST]
        for mode in CADENCE:
            for left, right in ((origin - PRE, origin), (origin, origin + POST)):
                rows.append(summarize(window, station, mode, left, right))
        minute = [t for t, mode, _, ok in window if mode == "2" and ok]
        if minute != slots(origin - PRE, origin + POST, 60):
            raise ValueError(f"Minute support changed: {station}")
        stations[station] = dict(
            deployment_id=d.id,
            latitude_n=d.lat,
            longitude_e=d.lon,
            longitude_360=d.lon % 360,
            inventory_reporting_class=d.class_name,
            annual_url=NDBC_URL + name,
            sha256=pin,
            file_total_rows=len(annual),
            window_rows=len(window),
            distinct_timestamps=len({s[0] for s in window}),
            missing_flags=dict(Counter(s[2] for s in window if not s[3])),
            mode_overlap=overlap(window),
            origin_bracket_s=[
                (max(t for t in minute if t < origin) - origin).total_seconds(),
                (min(t for t in minute if t >= origin) - origin).total_seconds(),
            ],
            first_24min_unique_minutes=sum(
                origin <= t < origin + timedelta(minutes=24) for t in minute
            ),
            nearest_pilot_probe_km=round(
                min(distance((d.lon, d.lat), point) for point in probes), 3
            ),
            south_margin_degrees=round(d.lat - bounds[2], 6),
            source_role="source_fit_excluded"
            if station == event["source_fitting"]
            else "candidate_unconfirmed",
            eligible=False,
        )
    return rows, dict(
        event_id=event["event_id"],
        origin_utc=event["origin_utc"],
        bounds_e_n=bounds,
        current_pilot_last_sample_s=1440,
        interval_s=[-3600, 5400],
        stop="exclusive",
        inputs=dict(
            inventory=INVENTORY_SHA256,
            index=INDEX_SHA,
            receipt=RECEIPT_PIN,
            event_screen=SCREEN_PIN,
            catalog=INPUTS[CATALOG],
            pilot=PILOT_PIN,
        ),
        deployment_inventory="https://www.ngdc.noaa.gov/hazard/json/dart_inventory.json",
        reference=event["reference"],
        coordinates="Historical inventory; no serial number or position columns in annual files",
        units="Water column in m. No detiding, conversion to eta, or arrival estimation",
        qc="Numeric presence only; no per-sample quality code, clock or drift verification",
        redistribution="unreviewed; local only",
        stations=stations,
    )


def build(out: Path) -> None:
    """Serialize deterministic summaries without replacing existing files."""
    if out.resolve() != out.absolute() or out.exists() and any(out.iterdir()):
        raise ValueError("Use a fresh destination")
    rows, result = audit()
    out.mkdir(parents=True, exist_ok=True)
    table = out / "windows.csv"
    with table.open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    result["windows_sha256"] = digest(table)
    with (out / "audit.json").open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(result, sort_keys=True, allow_nan=False, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    build(parser.parse_args().out)
