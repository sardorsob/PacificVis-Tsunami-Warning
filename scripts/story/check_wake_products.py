"""Audit exact-time differences for three archived Wake Island products."""

import argparse
import csv
import json
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from itertools import combinations
from math import isfinite
from pathlib import Path
from statistics import median
from typing import NotRequired, TypedDict, cast

ROOT = Path(__file__).resolve().parents[2]
COOPS = Path("data/raw/coops/contour-audit-v1")
IA = Path("data/raw/ia/windows-v1/ia-window-8d7e710c7ddecbc2f365/usp000gsmz/wake_A_2009.015")
ORIGIN = datetime.fromisoformat("2009-01-15T17:49:39.070Z")
VIEWER = (ORIGIN - timedelta(hours=6), ORIGIN + timedelta(hours=30))
COOPS_WINDOW = (datetime(2009, 1, 14, tzinfo=UTC), datetime(2009, 1, 18, tzinfo=UTC))
IA_WINDOW = (datetime(2009, 1, 15, tzinfo=UTC), datetime(2009, 1, 16, tzinfo=UTC))
PRODUCTS = (
    ("one_minute_water_level", "6a9a03b009b8f85276dea60622cc77495f4b5c2e6c772ba5f96f98ad76e68d3d"),
    ("water_level", "4eb3fb5330abbff0d129dccba6524713a374b6055add23f0097396ab03596868"),
    ("wake_A_2009.015", "023e0ec3a99a4b028c1a7473ccdc1901e6fd23fad0917e5f1ae5fde4ba952731"),
)

type Series = dict[datetime, float]
type Cell = str | int | float | None


class CoopsSample(TypedDict):
    t: str
    v: str
    q: NotRequired[str]


class CoopsArchive(TypedDict):
    metadata: dict[str, str]
    data: list[CoopsSample]


def read_product(path: Path, expected: str, *, ia: bool = False) -> tuple[Series, dict[str, Cell]]:
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch: {path}")
    clocks: Iterable[tuple[datetime, str, datetime | None]]
    if ia:
        station, sensor, _, layout, *samples = raw.decode("ascii").splitlines()
        if (
            station.split()[1:] != ["1890000", "NOS", "Continuous", "19.29", "166.618", "20090115"]
            or sensor != "NGWLMS m UTC 1 min MLLW NTWC Unfiltered"
            or not layout.startswith("Data Format: SampleTime(epochal 1/1/1970)")
        ):
            raise ValueError(f"Unexpected IA header: {path}")
        clocks = (
            (
                datetime.strptime(clock, "%Y%m%d%H%M%S").replace(tzinfo=UTC),
                value,
                datetime.fromtimestamp(int(epoch), tz=UTC),
            )
            for epoch, value, clock in (sample.split() for sample in samples)
        )
        start, stop = IA_WINDOW
        description = "NGWLMS m UTC 1 min MLLW NTWC Unfiltered"
    else:
        archive = cast(CoopsArchive, json.loads(raw))
        if archive["metadata"]["id"] != "1890000":
            raise ValueError(f"Unexpected CO-OPS station: {path}")
        clocks = (
            (datetime.strptime(row["t"], "%Y-%m-%d %H:%M").replace(tzinfo=UTC), row["v"], None)
            for row in archive["data"]
        )
        start, stop = COOPS_WINDOW
        flags = "/".join(sorted({row.get("q", "absent") for row in archive["data"]}))
        description = f"CO-OPS metric GMT STND; q={flags}; sensor/epoch not in payload"
    series: Series = {}
    seen: set[datetime] = set()
    exclusions = dict(disagreeing_clocks=0, nonfinite_values=0, off_minute_clock=0)
    for timestamp, value, epoch_timestamp in clocks:
        if not start <= timestamp < stop or timestamp in seen:
            raise ValueError(
                f"Timestamp outside declared capture or duplicated: {path}: {timestamp}"
            )
        seen.add(timestamp)
        exclusions["off_minute_clock"] += bool(timestamp.second)
        if epoch_timestamp is not None and epoch_timestamp != timestamp:
            exclusions["disagreeing_clocks"] += 1
            continue
        try:
            value = float(value)
        except (TypeError, ValueError):
            exclusions["nonfinite_values"] += 1
            continue
        if not isfinite(value):
            exclusions["nonfinite_values"] += 1
            continue
        series[timestamp] = value
    return series, dict(
        path=path.name,
        sha256=expected,
        metadata=description,
        archive_rows=len(seen),
        declared_start_utc=start.isoformat(),
        declared_stop_utc=stop.isoformat(),
        **exclusions,
    )


def compare_windows(
    left: Mapping[datetime, float],
    right: Mapping[datetime, float],
    start: datetime,
    stop: datetime,
) -> list[dict[str, Cell]]:
    def summary(label: str, lower: datetime, upper: datetime) -> dict[str, Cell]:
        a = {t for t, v in left.items() if lower <= t < upper and isfinite(v)}
        b = {t for t, v in right.items() if lower <= t < upper and isfinite(v)}
        differences = [left[t] - right[t] for t in sorted(a & b)]
        return dict(
            temporal_bin=label,
            start_utc=lower.isoformat(),
            stop_utc=upper.isoformat(),
            left_finite=len(a),
            right_finite=len(b),
            exact_pairs=len(differences),
            median_delta_m=median(differences) if differences else None,
            min_delta_m=min(differences) if differences else None,
            max_delta_m=max(differences) if differences else None,
            median_span_across_bins_m=None,
        )

    step = timedelta(hours=6)
    bins: list[dict[str, Cell]] = []
    overall = summary("all", start, stop)
    while start < stop:
        bins.append(summary(f"bin_{len(bins) + 1}", start, min(start + step, stop)))
        start += step
    medians = [m for r in bins if isinstance(m := r["median_delta_m"], (int, float))]
    if len(medians) >= 2:
        overall["median_span_across_bins_m"] = max(medians) - min(medians)
    return [overall, *bins]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True, help="Primary dataset checkout")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    products: list[tuple[str, Series, dict[str, Cell]]] = []
    for name, digest in PRODUCTS:
        ia = name == IA.name
        path = args.source_root / IA if ia else ROOT / COOPS / f"usp000gsmz-1890000-{name}.json"
        if ia and path.with_name(path.name + ".sha256").read_text().strip() != digest:
            raise ValueError(f"Unexpected IA sidecar: {path}")
        series, meta = read_product(path, digest, ia=ia)
        meta["path"] = str(path.relative_to(args.source_root if ia else ROOT))
        products.append((name, series, meta))
    rows: list[dict[str, Cell]] = []
    for (left, a, a_meta), (right, b, b_meta) in combinations(products, 2):
        ia_pair = right == IA.name
        capture_window = IA_WINDOW if ia_pair else COOPS_WINDOW
        for scope, window in (("viewer", VIEWER), ("common_capture", capture_window)):
            for result in compare_windows(a, b, *window):
                rows.append(
                    dict(
                        event_id="usp000gsmz",
                        station_id="1890000",
                        left_product=left,
                        right_product=right,
                        comparison="left minus right",
                        scope=scope,
                        interpretation="Descriptive; no datum/sensor correction or onset inference",
                        limitations=(
                            "Different declared datum/processing; reference epoch unverified; "
                            "off-minute IA timestamps not snapped to CO-OPS"
                            if ia_pair
                            else "Same requested datum; preliminary vs verified; "
                            "sensor/reference epoch unverified"
                        ),
                        **{f"left_{k}": v for k, v in a_meta.items()},
                        **{f"right_{k}": v for k, v in b_meta.items()},
                        **result,
                    )
                )
    with args.output.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
