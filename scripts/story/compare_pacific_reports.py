"""Screen published NTWC report clocks against two existing modeled travel fields.

These differences are descriptive, not errors against independent physical
arrival picks. Reports, places and event/site keys are not interchangeable.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from io import StringIO
from math import isclose, isfinite
from pathlib import Path
from time import monotonic
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from analysis.story.bathymetry import BathymetryGrid, load_bathymetry  # noqa: E402
from analysis.story.fast_marching import solve  # noqa: E402
from analysis.story.historical_relief import load_etopo  # noqa: E402
from scripts.story import benchmark_bathymetry as ce8  # noqa: E402
from scripts.story import screen_pacific_observations as ce20  # noqa: E402

OBSERVATIONS = Path("artifacts/eda/story/pacific-coverage-v1/observations.csv")
OBSERVATIONS_SHA = "a416610ad21f4135c1e556867b324cb6a802044441076f00491e0c3e20bbb9ab"
MODELS_SHA = "b417abb947a6dcc169971ae21e699c5d27bf51c9be684714bbc4cfc611c060f7"
OUTPUT = Path("artifacts/eda/story/pacific-observations-v1/report-comparisons.csv")
EVENT_COUNT, REPORT_COUNT = 41, 261
CLOCK_TOLERANCE_MIN = 0.00050001
GRIDS = ("gebco", "etopo")
type Record = dict[str, Any]
type Candidate = tuple[ce8.Row, float, float]


def report_clock(report: Record, origin_utc: str) -> tuple[float | None, str]:
    """Validate the reported UTC timestamp and its exported elapsed minutes."""
    if report.get("source_flags") != []:
        return None, "source_flags_hold"
    if (
        report.get("reported_origin") != "usgs_reviewed"
        or report.get("origin_offset_seconds") is not None
    ):
        return None, "origin_basis_hold"
    try:
        at = ce20.utc(report["reported_utc"])
        origin = ce20.utc(origin_utc)
    except (KeyError, TypeError, ValueError):
        return None, "clock_invalid"
    minutes = report.get("reported_minutes")
    if isinstance(minutes, bool) or not isinstance(minutes, (int, float)) or not isfinite(minutes):
        return None, "clock_invalid"
    elapsed = (at - origin).total_seconds() / 60
    if elapsed <= 0 or minutes <= 0:
        return None, "clock_nonpositive"
    if not isclose(minutes, elapsed, abs_tol=CLOCK_TOLERANCE_MIN, rel_tol=0):
        return None, "clock_mismatch"
    return float(minutes), "ok"


def reviewed_position(place: Record | None) -> tuple[tuple[float, float] | None, str]:
    """Admit reviewed coordinates only; never reassign reports to a site."""
    if place is None:
        return None, "location_missing"
    if place.get("position_status") != "reviewed":
        return None, "location_unreviewed"
    lon, lat = place.get("longitude"), place.get("latitude")
    if not (
        isinstance(lon, (int, float))
        and not isinstance(lon, bool)
        and -180 <= lon <= 180
        and isinstance(lat, (int, float))
        and not isinstance(lat, bool)
        and -90 <= lat <= 90
    ):
        return None, "location_invalid"
    return (float(lon), float(lat)), "ok"


def load_rows(root: Path, relative: Path, digest: str) -> dict[str, dict[str, str]]:
    """Reconcile an exact 41-row evidence table before any model execution."""
    payload = ce20.checked_bytes(root, str(relative), digest)
    rows = list(csv.DictReader(StringIO(payload.decode("utf-8"))))
    by_id = {row["event_id"]: row for row in rows}
    if len(rows) != EVENT_COUNT or len(by_id) != EVENT_COUNT:
        raise ValueError(f"Expected exactly 41 unique event rows: {relative}")
    return by_id


def report_rows(
    app_root: Path,
    event: Record,
    observation: dict[str, str],
    model: dict[str, str],
) -> tuple[list[ce8.Row], list[Candidate]]:
    """Keep all timed NTWC rows, with independent clock, place and model gates."""
    event_id, origin = observation["event_id"], observation["origin_utc"]
    pointer = event["arrivals"]
    if (
        pointer["path"] != f"story-arrivals-v2/{event_id}.json"
        or pointer["sha256"] != observation["arrivals_sha256"]
        or event["origin_time_utc"] != origin
        or model["origin_utc"] != origin
        or event["latitude"] != float(model["latitude"])
        or event["longitude"] != float(model["longitude"])
    ):
        raise ValueError(
            f"App receipt, source position or origin disagrees with frozen inputs: {event_id}"
        )
    payload: Record = json.loads(
        ce20.checked_bytes(
            app_root,
            pointer["path"],
            pointer["sha256"],
            pointer["bytes"],
        )
    )
    if (payload["event_id"], payload["origin_time_utc"]) != (event_id, origin):
        raise ValueError(f"Arrival asset identity mismatch: {event_id}")
    if payload["release"]["arrival_comparison_allowed"] is not False:
        raise ValueError(f"Unexpected descriptive asset release state: {event_id}")
    reports: list[Record] = [
        r for r in payload["reports"] if r["source"] == "ntwc" and r["reported_minutes"] is not None
    ]
    if (
        not len(reports)
        == int(observation["app_ntwc_reported"])
        == event["counts"]["ntwc_reported"]
    ):
        raise ValueError(f"NTWC report denominator mismatch: {event_id}")
    places: dict[str, Record] = {p["site_id"]: p for p in payload["places"]}
    if len(places) != len(payload["places"]):
        raise ValueError(f"Duplicate site ID: {event_id}")
    rows: list[ce8.Row] = []
    candidates: list[Candidate] = []
    for report in reports:
        minutes, clock_status = report_clock(report, origin)
        position, location_status = reviewed_position(places.get(report["site_id"]))
        lon, lat = position if position else (None, None)
        if observation["component_scope"] == "compound_unresolved":
            status = "compound_hold"
        elif observation["printed_date_status"] == "date_order_unresolved":
            status = "printed_date_hold"
        elif clock_status != "ok":
            status = clock_status
        elif location_status != "ok":
            status = location_status
        elif model["status"] != "complete":
            status = "paired_model_incomplete"
        else:
            status = "pending_station_grid_check"
        row: ce8.Row = dict(
            event_id=event_id,
            report_id=report["report_id"],
            origin_utc=origin,
            label=observation["label"],
            site_id=report["site_id"],
            place_text=report["place_text"],
            source="ntwc_reported_not_estimate",
            source_id=report["source_id"],
            source_sha256=report["source_sha256"],
            arrivals_sha256=pointer["sha256"],
            reported_utc=report["reported_utc"],
            reported_minutes=report["reported_minutes"],
            reported_text=report["reported_text"],
            reported_origin=report["reported_origin"],
            source_flags=json.dumps(report["source_flags"]),
            clock_status=clock_status,
            location_status=location_status,
            reviewed_lon=lon,
            reviewed_lat=lat,
            component_scope=observation["component_scope"],
            printed_date_status=observation["printed_date_status"],
            model_status=model["status"],
            status=status,
            physical_onset_validation="blocked_no_independently_reviewed_pick_manifest",
            **{
                f"{key}_{field}": None
                for key in GRIDS
                for field in (
                    "cell_row",
                    "cell_col",
                    "cell_elevation_m",
                    "cell_state",
                    "modeled_min",
                    "modeled_minus_reported_min",
                )
            },
        )
        rows.append(row)
        if status == "pending_station_grid_check" and position is not None and minutes is not None:
            candidates.append((row, *position))
    return rows, candidates


def compare_event(
    grids: dict[str, BathymetryGrid],
    candidates: list[Candidate],
    source: dict[str, str],
    deadline: float,
) -> None:
    """Sample both exact wet containing cells, freeing each field as soon as sampled."""
    longitude = np.array([lon for _, lon, _ in candidates])
    latitude = np.array([lat for _, _, lat in candidates])
    indices = {key: ce8.containing_pixels(grid, longitude, latitude) for key, grid in grids.items()}
    qualified = np.ones(len(candidates), dtype=bool)
    for key, grid in grids.items():
        y, x = indices[key]
        z = grid.elevation_m[y, x]
        eligible = np.isfinite(z) & (z < 0)
        qualified &= eligible
        for (row, _, _), cell_y, cell_x, elevation, wet in zip(
            candidates, y, x, z, eligible, strict=True
        ):
            row[f"{key}_cell_row"], row[f"{key}_cell_col"] = int(cell_y), int(cell_x)
            row[f"{key}_cell_elevation_m"] = float(elevation) if np.isfinite(elevation) else None
            row[f"{key}_cell_state"] = (
                "wet" if wet else "dry" if np.isfinite(elevation) else "nodata"
            )
    for keep, (row, _, _) in zip(qualified, candidates, strict=True):
        if not keep:
            row["status"] = (
                "station_dry"
                if any(row[f"{key}_cell_state"] == "dry" for key in GRIDS)
                else "station_nodata"
            )
    if not np.any(qualified):
        return
    pairs: dict[str, ce8.Floats] = {}
    for key, grid in grids.items():
        if monotonic() >= deadline:
            break
        y, x = indices[key]
        sy, sx = ce8.containing_pixels(
            grid, np.array([float(source["longitude"])]), np.array([float(source["latitude"])])
        )
        r, c = int(sy[0]), int(sx[0])
        z = float(grid.elevation_m[r, c])
        if not (
            source[f"{key}_source_state"] == "wet_solved"
            and z < 0
            and isfinite(z)
            and r == int(source[f"{key}_source_row"])
            and c == int(source[f"{key}_source_col"])
            and z == float(source[f"{key}_source_elevation_m"])
        ):
            raise ValueError(f"CE19 paired source cell mismatch: {source['event_id']}/{key}")
        field = solve(grid, r, c, "fmm")
        times = field[y[qualified], x[qualified]] / 60
        del field
        if np.any(np.isnan(times) | (times < 0)):
            raise ValueError(f"Invalid station travel times: {source['event_id']}/{key}")
        pairs[key] = times
    chosen = [row for keep, (row, _, _) in zip(qualified, candidates, strict=True) if keep]
    if len(pairs) != len(GRIDS):
        for row in chosen:
            row["status"] = "model_budget_unrun"
        return
    for index, row in enumerate(chosen):
        both = True
        for key in GRIDS:
            minutes = float(pairs[key][index])
            finite = isfinite(minutes)
            row[f"{key}_cell_state"] = "wet_reachable" if finite else "wet_unreachable"
            both &= finite
        if both:
            for key in GRIDS:
                minutes = float(pairs[key][index])
                row[f"{key}_modeled_min"] = minutes
                row[f"{key}_modeled_minus_reported_min"] = minutes - float(
                    str(row["reported_minutes"])
                )
        row["status"] = "compared_descriptive" if both else "station_unreachable"


def run(root: Path, output: Path, budget_seconds: float) -> None:
    """Process the frozen public rows in order with one global field at a time."""
    if not 0 < budget_seconds <= 500 or output.exists():
        raise ValueError("Require a new output and a positive model budget of at most 500 seconds")
    started = monotonic()
    deadline = started + budget_seconds
    frozen = ce20.frozen_rows(root, "coverage.csv")
    observations = load_rows(root, OBSERVATIONS, OBSERVATIONS_SHA)
    models = load_rows(root, OBSERVATIONS.with_name("models.csv"), MODELS_SHA)
    app_root = root / ce20.APP
    app: list[Record] = json.loads((app_root / "events.json").read_bytes())["events"]
    app_events = {event["event_id"]: event for event in app if event["layers"] is None}
    if not (frozen.keys() == observations.keys() == models.keys() == app_events.keys()):
        raise ValueError("Public app and three frozen input event scopes differ")
    rows: list[ce8.Row] = []
    batches: dict[str, list[Candidate]] = {}
    for event_id in frozen:
        if any(
            frozen[event_id][k] != observations[event_id][k]
            for k in ("origin_utc", "component_scope", "label")
        ):
            raise ValueError(f"Frozen identity differs: {event_id}")
        event_rows, candidates = report_rows(
            app_root, app_events[event_id], observations[event_id], models[event_id]
        )
        rows.extend(event_rows)
        if candidates:
            batches[event_id] = candidates
    if len(rows) != REPORT_COUNT or len({row["report_id"] for row in rows}) != REPORT_COUNT:
        raise ValueError("Expected all 261 unique reported NTWC IDs")
    print(
        f"Verified {len(rows)} report receipts; {len(batches)} batches before wet-cell checks",
        flush=True,
    )
    grids = {"gebco": load_bathymetry(root, 6), "etopo": load_etopo(root)}
    for event_id, candidates in batches.items():
        compare_event(grids, candidates, models[event_id], deadline)
        print(f"{event_id} ({monotonic() - started:.1f} s)", flush=True)
    if any(row["status"] == "pending_station_grid_check" for row in rows):
        raise ValueError("Unresolved report state")
    output.parent.mkdir(parents=True, exist_ok=True)
    ce8.write_table(output, rows)


def main() -> None:
    """Run the bounded offline descriptive comparison."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=ROOT / OUTPUT)
    parser.add_argument("--budget-seconds", type=float, default=480)
    args = parser.parse_args()
    run(args.source_root, args.output, args.budget_seconds)


if __name__ == "__main__":
    main()
