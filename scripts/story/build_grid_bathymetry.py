"""Reanalyze pinned, local-only FMM fields at matched six-minute registration."""

import argparse
import csv
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from analysis.story.atlas import DISPLAY_CRS
from analysis.story.bathymetry import (
    REFINEMENT_HASH,
    BathymetryGrid,
    FloatArray,
    load_bathymetry,
    source_cell,
)
from analysis.story.grid_gaps import summarize
from analysis.story.grid_scale import BLOCK, DRY, MISSING, WET
from analysis.story.historical_relief import ETOPO_SHA256
from scripts.story.audit_grid_pairs import (
    FIELD_RECEIPTS_SHA256,
    _receipts,  # pyright: ignore[reportPrivateUsage]
    _require_digest,  # pyright: ignore[reportPrivateUsage]
)
from scripts.story.benchmark_bathymetry import Row, containing_pixels, write_table
from scripts.story.build_grid_north import LEGACY_PINS, LEGACY_ROOT, PILOT, legacy_index
from scripts.story.export_grid_pairs import (
    GAP_BOUNDS,
    PLAYBACK_SHA256,
    RECORD,
    STATE_CODES,
    Mask,
    Sample,
    States,
    encode,
    sample_grid,
    screen,
)
from scripts.story.grid_scenarios import (
    CATALOG,
    INPUTS,
    LOCAL_ROOT,
    SCALE_HOLDS,
    Case,
    CatalogEvent,
    Cell,
    _states,  # pyright: ignore[reportPrivateUsage]
    candidates,
)
from scripts.story.preview_tsusy import HEIGHT, WIDTH, pixel_centres, verified
from scripts.story.retain_travel import FIELDS, ROOT, STORY, check_field, cohort, digest
from scripts.story.travel_probes import HORIZON_SECONDS, probe_axes

SUMMARY = STORY / "grid-bathymetry-v1"
PAYLOADS = LEGACY_ROOT / "approved"
SCENARIO_FIELDS = STORY / "grid-scenarios-v1/fields.csv"
SCENARIO_PIN = "e9e0ef760fc7c9dd20d849355869cd448676f27417b2fddf4b45792ed8c1d539"
EIGHT = LEGACY_ROOT / "eight-v1"
SCALE_PIN = "e62cd7fe8af88d4d22b04e543b27fa509bd4547591d86386a58edf34d408a72a"
AXES_PIN = "4034af3d7c5e42066104d0945aa9ffa3614aa80fc3ec8f54e85e4385ea7de1a2"
type Inputs = dict[tuple[str, str], tuple[Path, str, int]]


def inputs() -> tuple[dict[str, Case], Inputs]:
    """Bind 29 scenario and eight control triples to reviewed catalog and field receipts."""
    cases = candidates()
    fields: Inputs = {}
    rows = csv.DictReader(verified(SCENARIO_FIELDS, SCENARIO_PIN).decode().splitlines())
    for row in rows:
        eid, key = row["event_id"], row["field"]
        if key == "source" or eid in SCALE_HOLDS:
            continue
        case = cases[eid]
        event = case.event
        product = REFINEMENT_HASH if key == "gebco" else ETOPO_SHA256
        if (
            (eid, key) in fields
            or row["cohort"] != case.cohort
            or row["origin_utc"] != event["origin_time_utc"]
            or float(row["catalog_lat"]) != event["latitude"]
            or float(row["catalog_lon"]) != event["longitude"]
            or row["input_product_sha256"] != product
        ):
            raise ValueError(f"Scenario identity changed: {eid}/{key}")
        fields[eid, key] = LOCAL_ROOT / eid / f"{key}.npy", row["field_sha256"], int(row["finite"])

    controls = cohort()
    receipts = _receipts(controls)
    catalog: list[CatalogEvent] = json.loads(verified(CATALOG, INPUTS[CATALOG]))["events"]
    by_id = {event["event_id"]: event for event in catalog}
    if controls.keys() != LEGACY_PINS.keys() or controls.keys() & cases.keys():
        raise ValueError("Unexpected overlap or missing controls")
    for eid, control in controls.items():
        prior = legacy_index(eid, control)
        control_event = by_id[eid]
        if (
            control_event["origin_time_utc"] != control["origin_utc"]
            or control_event["latitude"] != float(control["latitude"])
            or control_event["longitude"] != float(control["longitude"])
        ):
            raise ValueError(f"Control catalog mismatch: {eid}")
        cases[eid] = Case(control_event, "retained", control)
        for key in ("etopo", "gebco"):
            receipt = receipts[eid, key]
            if key == "etopo" and receipt["axes_sha256"] != AXES_PIN:
                raise ValueError(f"Native axes changed: {eid}")
            fields[eid, key] = (
                FIELDS / f"{eid}-{key}.npy",
                receipt["seconds_sha256"],
                int(receipt["finite"]),
            )
        scale = EIGHT / eid / "scale"
        pin = prior["pairs"]["scale"]["b_field"]
        sources = verified(scale / "sources.csv", pin["source_receipt_sha256"])
        (row,) = csv.DictReader(sources.decode().splitlines())
        if (
            row["event_id"] != eid
            or row["origin_utc"] != control["origin_utc"]
            or row["grid_sha256"] != SCALE_PIN
            or pin["grid_sha256"] != SCALE_PIN
            or row["seconds_sha256"] != pin["seconds_sha256"]
            or row["native_seconds_sha256"] != fields[eid, "etopo"][1]
            or row["field_receipts_sha256"] != FIELD_RECEIPTS_SHA256
        ):
            raise ValueError(f"Scale receipt mismatch: {eid}")
        fields[eid, "scale"] = (
            scale / f"{eid}-etopo6.npy",
            row["seconds_sha256"],
            int(row["finite"]),
        )
    for eid in SCALE_HOLDS:
        del cases[eid]
    if len(cases) != 37 or fields.keys() != {
        (eid, key) for eid in cases for key in ("etopo", "scale", "gebco")
    }:
        raise ValueError("Incomplete matched bathymetry cohort")
    return cases, fields


def grids() -> dict[str, tuple[BathymetryGrid, States]]:
    """Use only the retained native registration and masks for D-034, never native depths."""
    axes = FIELDS / "etopo.npz"
    _require_digest(axes, AXES_PIN)
    with np.load(axes, allow_pickle=False) as saved:
        wet = saved["wet"]
        native = BathymetryGrid(saved["lon"], saved["lat"], np.broadcast_to(np.nan, wet.shape))
        states = np.where(wet, WET, DRY).astype(np.uint8)
        states[saved["nodata"]] = MISSING
    path = EIGHT / PILOT / "scale/etopo6.npz"
    _require_digest(path, SCALE_PIN)
    with np.load(path, allow_pickle=False) as saved:
        scale = BathymetryGrid(saved["lon"], saved["lat"], saved["elevation_m"])
        blocks = saved["state"]
    gebco = load_bathymetry(ROOT, 6)
    for axis, other in ((scale.lon, gebco.lon), (scale.lat, gebco.lat)):
        if not np.allclose(axis, other, rtol=0, atol=1e-10):
            raise ValueError("Six-minute axes do not align")
    return dict(etopo=(native, states), scale=(scale, blocks), gebco=(gebco, _states(gebco)))


def seeds(
    case: Case, native: BathymetryGrid, scale: BathymetryGrid, gebco: BathymetryGrid
) -> dict[str, Cell]:
    """Reject source relocation, boundary disagreements, and invalid matched blocks."""
    y, x = (int(case.reference[f"etopo_source_{axis}"]) for axis in ("row", "col"))
    lon, lat = case.event["longitude"], case.event["latitude"]
    rows, cols = containing_pixels(native, np.array([lon]), np.array([lat]))
    if (int(rows[0]), int(cols[0])) != (y, x):
        raise ValueError("Native registration mismatch")
    block = source_cell(scale, lon, lat)
    if block != (y // BLOCK, x // BLOCK) or block != case.locate(gebco, "gebco"):
        raise ValueError(f"Six-minute source mismatch: {case.event['event_id']}")
    return {"etopo": (y, x), "scale": block, "gebco": block}


def read_field(receipt: tuple[Path, str, int], wet: Mask, cell: Cell) -> FloatArray:
    """Bind the retained field to the input receipt, water support and unique zero."""
    path, pin, count = receipt
    _require_digest(path, pin)
    field: FloatArray = np.load(path, mmap_mode="r", allow_pickle=False)
    check_field(field, wet, *cell)
    if int(np.count_nonzero(np.isfinite(field))) != count:
        raise ValueError(f"Reachability changed: {path}")
    return field


def pair(a: Sample, b: Sample, native: Sample, outside: Mask) -> tuple[bytes, Row]:
    """Compare ETOPO6 to GEBCO6 while independently requiring native product eligibility."""
    state, stats = screen(a, b, b, outside, native=native)
    return encode(a.seconds, b.seconds, a.depth, b.depth, state).tobytes(order="C"), stats


def export(staging: Path, cases: dict[str, Case], fields: Inputs) -> None:
    """Recompute display masks and offline statistics before publishing any file."""
    grids_by_name = grids()
    lon, lat = pixel_centres()
    outside = ~(np.isfinite(lon) & np.isfinite(lat))
    area = probe_axes()[2]
    coverage: list[Row] = []
    entries: list[dict[str, object]] = []
    for eid, case in sorted(cases.items()):
        cells = seeds(
            case, grids_by_name["etopo"][0], grids_by_name["scale"][0], grids_by_name["gebco"][0]
        )
        samples: dict[str, Sample] = {}
        probes: dict[str, FloatArray] = {}
        for key, (grid, states) in grids_by_name.items():
            field = read_field(fields[eid, key], states == WET, cells[key])
            samples[key], probes[key], _ = sample_grid(grid, field, states, lon, lat)
        stats = summarize(probes["scale"], probes["gebco"], area)
        if stats["both_finite_count"] != 42093:
            raise ValueError(f"Unexpected common probe support: {eid}")
        payload, display = pair(samples["scale"], samples["gebco"], samples["etopo"], outside)
        row: Row = dict(event_id=eid, pair="bathymetry", a_field="etopo6", b_field="gebco")
        coverage.append(row | stats | display)
        filename = f"{eid}.bathymetry.bin"
        with (staging / filename).open("xb") as handle:
            handle.write(payload)
        record = dict(
            file=filename,
            byte_length=len(payload),
            sha256=sha256(payload).hexdigest(),
            state_counts={name: display[f"display_{name}"] for name in STATE_CODES},
        )
        entries.append(
            dict(
                id=eid,
                origin_utc=case.event["origin_time_utc"],
                longitude=case.event["longitude"],
                latitude=case.event["latitude"],
                fields={key: fields[eid, key][1] for key in cells},
                pairs=dict(bathymetry=record),
            )
        )
        print(eid, display["display_valid"], flush=True)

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
        d034_receipt_sha256=PLAYBACK_SHA256,
        scale_grid_sha256=SCALE_PIN,
        gebco_grid_sha256=REFINEMENT_HASH,
        native_axes_sha256=AXES_PIN,
        scenario_fields_sha256=SCENARIO_PIN,
        native_fields_sha256=FIELD_RECEIPTS_SHA256,
        coverage=dict(file="coverage.csv", sha256=digest(staging / "coverage.csv")),
        events=entries,
    )
    with (staging / "index.json").open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(index, sort_keys=True, indent=2, allow_nan=False) + "\n")


def build(output_root: Path = ROOT) -> None:
    """Generate using pinned project inputs. Refuse to overwrite any previous result."""
    root = output_root.resolve()
    if root != ROOT and not root.is_relative_to(LEGACY_ROOT):
        raise ValueError("Alternate output must be under data/interim/scale-v1")
    summary = root / SUMMARY.relative_to(ROOT)
    payloads = root / PAYLOADS.relative_to(ROOT)
    cases, fields = inputs()
    destinations = {f"{eid}.bathymetry.bin": payloads for eid in cases}
    destinations.update({"coverage.csv": summary, "index.json": summary})
    for name, directory in destinations.items():
        if directory.resolve() != directory or (directory / name).exists():
            raise ValueError(f"Expected fresh bathymetry destination: {directory / name}")
    payloads.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=payloads) as tmp:
        staging = Path(tmp)
        export(staging, cases, fields)
        summary.mkdir(parents=True, exist_ok=True)
        published: list[Path] = []
        try:
            for name, directory in destinations.items():
                target = directory / name
                target.hardlink_to(staging / name)
                published.append(target)
        except OSError:
            for target in reversed(published):
                if target.exists() and target.samefile(staging / target.name):
                    target.unlink()
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, default=ROOT)
    build(parser.parse_args().output_root)
