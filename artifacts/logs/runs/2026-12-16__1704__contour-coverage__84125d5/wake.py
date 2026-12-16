"""Recheck both Wake products using existing display QA without exporting traces."""

import csv
import json
import statistics
import sys
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path.cwd()))
from scripts.normalize_audit_waveforms import _coops, _coverage, event_window

out = Path("artifacts/eda/story/contour-coverage") / Path(__file__).parent.name
eid = "usp000gsmz"
origin = next(
    e["origin_time_utc"]
    for e in json.loads(Path("app/demo-public/data/events.json").read_bytes())["events"]
    if e["event_id"] == eid
)
products = [
    [
        "one_minute_water_level",
        "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?product=one_minute_water_level&application=pacific_tsunami_warning_time&begin_date=20090114&end_date=20090117&datum=STND&station=1890000&time_zone=gmt&units=metric&format=json",
    ],
    [
        "water_level",
        "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?product=water_level&application=pacific_tsunami_warning_time&begin_date=20090114&end_date=20090117&datum=STND&station=1890000&time_zone=gmt&units=metric&format=json",
    ],
]
expected = [
    "6a9a03b009b8f85276dea60622cc77495f4b5c2e6c772ba5f96f98ad76e68d3d",
    "4eb3fb5330abbff0d129dccba6524713a374b6055add23f0097396ab03596868",
]
results = []
series = []
for (product, url), digest in zip(products, expected, strict=True):
    path = Path(f"data/raw/coops/contour-audit-v1/{eid}-1890000-{product}.json")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError(path)
    rows, meta = _coops(SimpleNamespace(url=url), raw, event_window(datetime.fromisoformat(origin)))
    meta["source_id"] = path.stem
    key = (
        eid,
        meta["station_key"],
        meta["sensor"],
        meta["declared_cadence_seconds"],
        meta["units"],
        meta["vertical_datum"],
        None,
        None,
    )
    (check,) = _coverage({key: [(meta, rows)]}, {eid: dict(usgs_time=origin)})
    assert not check["duplicate_timestamp_rows"] and not check["invalid_timestamp_rows"]
    series.append(
        {
            r["timestamp_utc"]: float(r["numeric_value"])
            for r in rows
            if r["value_state"] == "finite_numeric"
            and datetime.fromisoformat(check["window_start_utc"])
            <= datetime.fromisoformat(r["timestamp_utc"])
            < datetime.fromisoformat(check["window_stop_utc"])
        }
    )
    flags = sorted({s.get("q", "absent") for s in json.loads(raw)["data"]})
    results.append(
        dict(
            product=product,
            **check,
            url=url,
            path=str(path),
            sha256=digest,
            accessed_on="2026-12-16",
            quality_values=";".join(flags),
            reuse="research only; unreviewed",
            state="candidate only, not released",
        )
    )
a, b = series
diffs = [a[t] - b[t] for t in sorted(a.keys() & b.keys())]
for r in results:
    r.update(
        shared_bins=len(diffs),
        median_1min_minus_6min_m=round(statistics.median(diffs), 5),
        min_delta_m=round(min(diffs), 5),
        max_delta_m=round(max(diffs), 5),
    )
    print(
        [
            r[k]
            for k in (
                "product",
                "usable_bins",
                "expected_bins",
                "longest_supported_minutes",
                "display_eligible",
                "quality_values",
                "shared_bins",
                "median_1min_minus_6min_m",
                "min_delta_m",
                "max_delta_m",
            )
        ]
    )
with (out / "wake-screen.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(results[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(results)
