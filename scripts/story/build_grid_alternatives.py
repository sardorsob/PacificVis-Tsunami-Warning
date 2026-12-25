"""Export separate coastal and named-component model comparisons for local use only."""

import argparse
import csv
import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import numpy as np

from analysis.story.atlas import DISPLAY_CRS
from analysis.story.bathymetry import (
    REFINEMENT_HASH,
    BathymetryGrid,
    FloatArray,
    load_bathymetry,
    source_cell,
)
from analysis.story.fast_marching import solve
from analysis.story.grid_gaps import summarize
from analysis.story.grid_scale import WET, coarsen
from analysis.story.historical_relief import ETOPO_SHA256, load_etopo
from scripts.story.benchmark_bathymetry import Row, containing_pixels, write_table
from scripts.story.build_compound_source import LOCAL_ROOT as COMPONENT_ROOT
from scripts.story.build_compound_source import SCENARIOS, source_event
from scripts.story.build_grid_bathymetry import SCENARIO_FIELDS, SCENARIO_PIN, read_field
from scripts.story.coastal_scale import FIELD_ROOT, REPORT_ROOT, coarsen_four
from scripts.story.export_grid_pairs import (
    GAP_BOUNDS,
    RECORD,
    STATE_CODES,
    Mask,
    Sample,
    States,
    encode,
    sample_display,
    screen,
)
from scripts.story.fine_relief import FINE_PIN, load_fine
from scripts.story.grid_scenarios import (
    CATALOG,
    INPUTS,
    LOCAL_ROOT,
    SCALE_HOLDS,
    CatalogEvent,
    Cell,
    _cell,  # pyright: ignore[reportPrivateUsage]
    _states,  # pyright: ignore[reportPrivateUsage]
    north_seed,
)
from scripts.story.preview_tsusy import HEIGHT, WIDTH, pixel_centres, verified
from scripts.story.retain_travel import ROOT, STORY, check_field, digest
from scripts.story.torres_depth_test import source_component
from scripts.story.travel_probes import HORIZON_SECONDS, probe_axes

COASTAL_PIN = "93cf19f70d2bec34fd497d3ce3de27eb484f132ee15398c81268f5f3270d4cbb"
COMPONENT_PIN = "d53fe07e505c4a00b2cd7e363f5f1d46124599981b9d493b5d7e21018f0f7c91"
RUN = COMPONENT_ROOT / "run-v1-final"
SUMMARY = STORY / "grid-alternatives-v1"
INTERIM = ROOT / "data/interim/grid-alternatives-v1"
COASTAL = REPORT_ROOT / "results.json"
COMPONENTS = STORY / "compound-source-v1/receipt.json"
PAIRS = {
    "product": ("etopo", "gebco"),
    "scale": ("etopo", "scale"),
    "source": ("etopo", "source"),
    "bathymetry": ("scale", "gebco"),
    "coastal": ("etopo", "etopo4"),
    "fine": ("etopo", "gebco2"),
}
type Receipts = dict[str, tuple[Path, str, int]]
type Grids = dict[str, tuple[BathymetryGrid, States]]


@dataclass(frozen=True)
class Measured:
    """One model sampled on two independent supports."""

    display: Sample
    probes: FloatArray
    pin: str
    seed: Row


def inventory() -> tuple[dict[str, CatalogEvent], dict[str, Receipts]]:
    """Join exact catalog clocks and coordinates to the three fixed input cohorts."""
    catalog: list[CatalogEvent] = json.loads(verified(CATALOG, INPUTS[CATALOG]))["events"]
    selected = SCALE_HOLDS | SCENARIOS
    events = {e["event_id"]: e for e in catalog if e["event_id"] in selected}
    if events.keys() != selected or len(selected) != 5:
        raise ValueError("Unexpected catalog membership")
    fields: dict[str, Receipts] = {eid: {} for eid in events}
    rows = csv.DictReader(verified(SCENARIO_FIELDS, SCENARIO_PIN).decode().splitlines())
    for row in rows:
        eid, key = row["event_id"], row["field"]
        if eid not in SCALE_HOLDS or key not in ("etopo", "gebco"):
            continue
        ev = events[eid]
        if (
            row["origin_utc"] != ev["origin_time_utc"]
            or float(row["catalog_lon"]) != ev["longitude"]
            or float(row["catalog_lat"]) != ev["latitude"]
            or row["input_product_sha256"] != (ETOPO_SHA256 if key == "etopo" else REFINEMENT_HASH)
            or key in fields[eid]
        ):
            raise ValueError(f"Baseline identity changed: {eid}/{key}")
        fields[eid][key] = LOCAL_ROOT / eid / f"{key}.npy", row["field_sha256"], int(row["finite"])
    coastal: dict[str, Any] = json.loads(verified(COASTAL, COASTAL_PIN))["events"]
    if coastal.keys() != SCALE_HOLDS:
        raise ValueError("Unexpected coastal cohort")
    for eid, case in coastal.items():
        event = events[eid]
        if case["epicentre"] != dict(
            lon=event["longitude"], lat=event["latitude"], origin_utc=event["origin_time_utc"]
        ):
            raise ValueError(f"Coastal identity changed: {eid}")
        if case["status"] == "compared":
            if fields[eid]["etopo"][1] != case["fields"]["2min"]["sha256"]:
                raise ValueError(f"Native field changed: {eid}")
            meta = case["fields"]["4min"]
            fields[eid]["etopo4"] = (
                FIELD_ROOT / f"{eid}-4min.npy",
                meta["sha256"],
                int(meta["reachable_cells"]),
            )
        elif case["reason"] != "source_block_mixed":
            raise ValueError(f"Unexpected coastal hold: {eid}")
    receipt: dict[str, Any] = json.loads(verified(COMPONENTS, COMPONENT_PIN))
    for group in receipt["groups"]:
        for component in group["components"]:
            eid = component["id"]
            if eid not in SCENARIOS:
                continue
            event = events[eid]
            original = source_event(eid)
            scenario = component["point_scenario"]
            if (
                fields[eid]
                or not component["component_scenario_authorized"]
                or scenario["status"] != "hypothetical_component_only"
                or scenario["time_zero_utc"] != event["origin_time_utc"]
                or original["catalog_origin_utc"] != event["origin_time_utc"]
                or original["latitude"] != event["latitude"]
                or original["longitude"] != event["longitude"]
            ):
                raise ValueError(f"Component identity changed: {eid}")
            for key, meta in scenario["fields"].items():
                fields[eid][key] = RUN / eid / f"{key}.npy", meta["sha256"], int(meta["finite"])
            if fields[eid].keys() != {"etopo", "gebco", "scale", "source"}:
                raise ValueError(f"Incomplete component inputs: {eid}")
    if sum(map(len, fields.values())) != 16:
        raise ValueError("Incomplete retained field inventory")
    return events, fields


def sample_probes(grid: BathymetryGrid, field: FloatArray) -> FloatArray:
    """Use containing cells on every grid. The fixed probes fall off centre at 4′."""
    lon, lat, _ = probe_axes()
    row, col = containing_pixels(grid, np.tile(lon, len(lat)), np.repeat(lat, len(lon)))
    return field[row, col]


def solve_fine(grid: BathymetryGrid, cell: Cell) -> FloatArray:
    """Require exact equality with a separately labeled periodic four-neighbor component."""
    field = solve(grid, *cell, "fmm", periodic=True)
    check_field(field, grid.elevation_m < 0, *cell)
    if not np.array_equal(np.isfinite(field), source_component(grid.elevation_m, cell)):
        raise ValueError("Fine FMM support differs from periodic wet connectivity")
    return field


def measure(
    event: CatalogEvent, receipts: Receipts, grids: Grids, lon: FloatArray, lat: FloatArray
) -> dict[str, Measured]:
    """Preserve catalog cells, with an explicit one-row north seed only for source."""
    eid = event["event_id"]
    x, y = event["longitude"], event["latitude"]
    measured: dict[str, Measured] = {}
    for key in [*receipts, *(["gebco2"] if eid in SCALE_HOLDS else [])]:
        grid, states = grids[key]
        cell = source_cell(grid, x, y)
        if key == "source":
            shifted, reason = north_seed(grid, cell)
            if shifted is None:
                raise ValueError(f"Unavailable north source: {eid}/{reason}")
            cell = shifted
        if key == "gebco2":
            field = solve_fine(grid, cell)
            pin = sha256(memoryview(field)).hexdigest()
        else:
            field = read_field(receipts[key], states == WET, cell)
            pin = receipts[key][1]
        measured[key] = Measured(
            sample_display(grid, field, states, lon, lat),
            sample_probes(grid, field),
            pin,
            _cell(grid, *cell),
        )
        del field
    return measured


def comparison(kind: str, measured: dict[str, Measured], outside: Mask) -> tuple[bytes, Row]:
    """Keep full-area unfiltered probes independent of the display support."""
    left, right = PAIRS[kind]
    a, b = measured[left], measured[right]
    native, gebco = measured["etopo"].display, measured["gebco"].display
    state, display = screen(a.display, b.display, gebco, outside, native=native)
    encoded = encode(a.display.seconds, b.display.seconds, a.display.depth, b.display.depth, state)
    stats = summarize(a.probes, b.probes, probe_axes()[2])
    return encoded.tobytes(order="C"), stats | display


def export(staging: Path) -> None:
    events, fields = inventory()
    native = load_etopo(ROOT)
    gebco = load_bathymetry(ROOT, 6)
    grids: Grids = dict(etopo=(native, _states(native)), gebco=(gebco, _states(gebco)))
    grids["source"] = grids["etopo"]
    grids["scale"] = coarsen(native)
    grids["etopo4"] = coarsen_four(native)
    fine = load_fine()
    if not all(
        np.allclose(a, b, rtol=0, atol=1e-10)
        for a, b in ((native.lon, fine.lon), (native.lat, fine.lat))
    ):
        raise ValueError("Two-minute relief grids do not align")
    grids["gebco2"] = fine, _states(fine)
    lon, lat = pixel_centres()
    outside = ~(np.isfinite(lon) & np.isfinite(lat))
    coverage: list[Row] = []
    entries: list[dict[str, object]] = []
    for eid, event in sorted(events.items()):
        measured = measure(event, fields[eid], grids, lon, lat)
        records: dict[str, object] = {}
        holds: dict[str, str] = {}
        for kind, (left, right) in PAIRS.items():
            if eid in SCENARIOS and kind in {"coastal", "fine"}:
                continue
            if eid in SCALE_HOLDS and kind not in {"coastal", "fine"}:
                continue
            if right not in measured:
                holds[kind] = "source_block_mixed"
                continue
            payload, stats = comparison(kind, measured, outside)
            if not stats["display_valid"] or not stats["both_finite_count"]:
                raise ValueError(f"No paired support: {eid}/{kind}")
            row: Row = dict(event_id=eid, pair=kind, a_field=left, b_field=right)
            coverage.append(row | stats)
            filename = f"{eid}.{kind}.bin"
            with (staging / filename).open("xb") as out:
                out.write(payload)
            records[kind] = dict(
                file=filename,
                byte_length=len(payload),
                sha256=sha256(payload).hexdigest(),
                state_counts={name: stats[f"display_{name}"] for name in STATE_CODES},
            )
            print(eid, kind, stats["display_valid"], stats["absolute_mean_min"], flush=True)
        entries.append(
            dict(
                id=eid,
                origin_utc=event["origin_time_utc"],
                longitude=event["longitude"],
                latitude=event["latitude"],
                component_only=eid in SCENARIOS,
                fields={
                    key: dict(sha256=value.pin, seed=value.seed) for key, value in measured.items()
                },
                pairs=records,
                holds=holds,
            )
        )
    write_table(staging / "coverage.csv", coverage)
    index = dict(
        schema_version=1,
        width=WIDTH,
        height=HEIGHT,
        stride_bytes=RECORD.itemsize,
        byte_order="little-endian",
        projection=DISPLAY_CRS,
        pixel_size_m=20000,
        row_order="north-first; west-to-east",
        state_codes=STATE_CODES,
        time_zero="catalog_origin_hypothetical_point_source",
        solver="spherical first-order FMM; 4-connected; longitude periodic",
        maximum_spread_seconds=GAP_BOUNDS[-1],
        selected_horizon_seconds=HORIZON_SECONDS,
        etopo_sha256=ETOPO_SHA256,
        gebco6_sha256=REFINEMENT_HASH,
        gebco2_manifest_sha256=FINE_PIN,
        scenario_fields_sha256=SCENARIO_PIN,
        coastal_sha256=COASTAL_PIN,
        component_sha256=COMPONENT_PIN,
        coverage=dict(file="coverage.csv", sha256=digest(staging / "coverage.csv")),
        events=entries,
    )
    with (staging / "index.json").open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(index, sort_keys=True, indent=2, allow_nan=False) + "\n")


def build(output_root: Path = ROOT) -> None:
    """Stage first; expose ignored payloads and tracked summaries without replacing prior files."""
    root = output_root.resolve()
    if root != ROOT and not root.is_relative_to(INTERIM):
        raise ValueError("Use a fresh output under data/interim/grid-alternatives-v1")
    summary = root / SUMMARY.relative_to(ROOT)
    approved = root / INTERIM.relative_to(ROOT) / "approved"
    if (
        approved.exists()
        or approved.resolve() != approved
        or summary.resolve() != summary
        or any((summary / name).exists() for name in ("coverage.csv", "index.json"))
    ):
        raise ValueError("Expected fresh alternative outputs")
    approved.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=approved.parent) as tmp:
        stage = Path(tmp)
        export(stage)
        summary.mkdir(parents=True, exist_ok=True)
        approved.mkdir()
        published: list[Path] = []
        try:
            for payload in [
                *sorted(stage.glob("*.bin")),
                stage / "coverage.csv",
                stage / "index.json",
            ]:
                target = (approved if payload.suffix == ".bin" else summary) / payload.name
                target.hardlink_to(payload)
                published.append(target)
        except OSError:
            for target in reversed(published):
                if target.exists() and target.samefile(stage / target.name):
                    target.unlink()
            # A concurrent file must survive rollback. Only remove our empty directory.
            try:
                approved.rmdir()
            except OSError:
                pass
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, default=ROOT)
    build(parser.parse_args().output_root)
