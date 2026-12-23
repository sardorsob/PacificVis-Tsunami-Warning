"""Build one independent, local-only D-037 point-source sensitivity case."""

import argparse
import csv
import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import TypedDict

import numpy as np

from analysis.story.atlas import DISPLAY_CRS
from analysis.story.bathymetry import (
    REFINEMENT_HASH,
    BathymetryGrid,
    FloatArray,
    haversine_m,
    load_bathymetry,
    source_cell,
)
from analysis.story.fast_marching import solve
from analysis.story.grid_gaps import summarize
from analysis.story.grid_scale import BLOCK, DRY, MISSING, STATE_NAMES, WET, coarsen
from analysis.story.historical_relief import ETOPO_SHA256, load_etopo
from scripts.story.benchmark_bathymetry import Row, write_table
from scripts.story.export_grid_pairs import (
    GAP_BOUNDS,
    RECORD,
    STATE_CODES,
    Mask,
    Sample,
    States,
    encode,
    sample_grid,
    screen,
)
from scripts.story.preview_tsusy import HEIGHT, WIDTH, pixel_centres, verified
from scripts.story.retain_travel import MODELS, ROOT, STORY, check_field, digest
from scripts.story.torres_depth_test import source_component
from scripts.story.travel_probes import HORIZON_SECONDS, probe_axes

CATALOG = ROOT / "app/demo-public/data/events.json"
CONTROLS = STORY / "travel-time-v1/controls.csv"
ADMISSION = STORY / "tsusy-validation-v1/admission.csv"
MODEL_ROWS = STORY / "pacific-coverage-v1/models.csv"
INPUTS = {
    CATALOG: "1ec0d8ad3e4f570c87a6c681ae067ecc57ca16ca15e22cdd911df95a81985986",
    CONTROLS: "e1a12a4f3a43255464f0cf0e92eadf964f4ef1270e264392e76711cb6124fe23",
    ADMISSION: "783bc196feb16c2e2fba6ab4e96c46579b30488c3ed2809a7f415c67120ea22c",
    MODEL_ROWS: MODELS,
}
LOCAL_ROOT = ROOT / "data/interim/grid-scenarios-v1"
SCALE_HOLDS = frozenset({"official20100227063411530_30", "usp0009j4n", "usp000bbpf"})
type Cell = tuple[int, int]


class CatalogEvent(TypedDict):
    event_id: str
    origin_time_utc: str
    latitude: float
    longitude: float
    layers: object


@dataclass(frozen=True)
class Case:
    """Exact catalog event and its independently measured source registration."""

    event: CatalogEvent
    cohort: str
    reference: dict[str, str]

    def locate(self, grid: BathymetryGrid, name: str) -> Cell:
        """Use the exact catalog cell; check its row, column and elevation."""
        position = source_cell(grid, self.event["longitude"], self.event["latitude"])
        expected = (
            int(self.reference[f"{name}_source_row"]),
            int(self.reference[f"{name}_source_col"]),
        )
        if position != expected or grid.elevation_m[position] != float(
            self.reference[f"{name}_source_elevation_m"]
        ):
            raise ValueError(f"Source registration changed: {self.event['event_id']}/{name}")
        return position


def _rows(path: Path) -> list[dict[str, str]]:
    return list(csv.DictReader(verified(path, INPUTS[path]).decode("utf-8").splitlines()))


def candidates() -> dict[str, Case]:
    """Join only the review-approved eight controls and 24 native-research IDs."""
    events: list[CatalogEvent] = json.loads(verified(CATALOG, INPUTS[CATALOG]))["events"]
    catalog = {event["event_id"]: event for event in events}
    controls: dict[str, dict[str, str]] = {}
    counts: dict[str, int] = {}
    for row in _rows(CONTROLS):
        eid = row["event_id"]
        if any(row[f"{key}_status"] != "wet_source" for key in ("etopo", "gebco")):
            raise ValueError(f"Control source is not wet: {eid}")
        source = {k: v for k, v in row.items() if "_source_" in k}
        if controls.setdefault(eid, source) != source:
            raise ValueError(f"Inconsistent control source: {eid}")
        counts[eid] = counts.get(eid, 0) + 1
    models = _rows(MODEL_ROWS)
    complete = {row["event_id"]: row for row in models if row["status"] == "complete"}
    admission = _rows(ADMISSION)
    native = {
        row["event_id"] for row in admission if row["source_disposition"] == "native_research_only"
    }
    research = catalog.keys() & native & complete.keys()
    if not (
        len(events) == len(catalog) == 49
        and len(controls) == 8
        and controls.keys()
        == {eid for eid, event in catalog.items() if event["layers"] is not None}
        and set(counts.values()) == {27}
        and len(models) == len({row["event_id"] for row in models})
        and len(admission) == len({row["event_id"] for row in admission}) == 33
        and len(research) == 24
        and not (research & controls.keys())
        and SCALE_HOLDS <= (research | controls.keys())
    ):
        raise ValueError("Unexpected D-037 catalog, control or research cohort")
    cases = {eid: Case(catalog[eid], "noaa", row) for eid, row in controls.items()}
    for eid in sorted(research):
        event, row = catalog[eid], complete[eid]
        if not (
            event["origin_time_utc"] == row["origin_utc"]
            and event["longitude"] == float(row["longitude"])
            and event["latitude"] == float(row["latitude"])
            and all(row[f"{key}_source_state"] == "wet_solved" for key in ("etopo", "gebco"))
        ):
            raise ValueError(f"Catalog/source mismatch: {eid}")
        cases[eid] = Case(event, "ih", row)
    return cases


def north_seed(grid: BathymetryGrid, source: Cell) -> tuple[Cell | None, str]:
    """Move one native row north; never move east, wrap latitude, or find a substitute."""
    row, col = source
    if not (
        0 <= row < grid.lat.size and 0 <= col < grid.lon.size and np.all(np.diff(grid.lat) > 0)
    ):
        raise ValueError("North requires a valid source on an ascending latitude axis")
    if row + 1 == grid.lat.size:
        return None, "outside"
    elevation = float(grid.elevation_m[row + 1, col])
    if not np.isfinite(elevation):
        return None, "missing"
    if elevation >= 0:
        return None, "dry"
    return (row + 1, col), "wet"


def _cell(grid: BathymetryGrid, row: int, col: int) -> Row:
    elevation = float(grid.elevation_m[row, col])
    return dict(
        row=row,
        col=col,
        longitude=float(grid.lon[col]),
        latitude=float(grid.lat[row]),
        elevation_m=elevation if np.isfinite(elevation) else None,
    )


def _states(grid: BathymetryGrid) -> States:
    states = np.full(grid.elevation_m.shape, DRY, dtype=np.uint8)
    states[grid.elevation_m < 0] = WET
    states[~np.isfinite(grid.elevation_m)] = MISSING
    return states


def _measure(
    grid: BathymetryGrid,
    states: States,
    cell: Cell,
    out: Path,
    field_name: str,
    lon: FloatArray,
    lat: FloatArray,
    reference: dict[str, str] | None = None,
) -> tuple[Sample, FloatArray, Row, dict[str, object]]:
    field = solve(grid, *cell, "fmm", periodic=True)
    check_field(field, states == WET, *cell)
    finite = np.isfinite(field)
    if not np.array_equal(finite, source_component(grid.elevation_m, cell)):
        raise ValueError(
            f"FMM reachability differs from independent periodic connectivity: {field_name}"
        )
    sample, probes, counts = sample_grid(grid, field, states, lon, lat)
    if reference is not None:
        for label, expected in (("wet", "wet"), ("wet_reachable", "reachable")):
            for unit in ("count", "area_km2"):
                value = counts[f"{label}_{unit}"]
                if not isinstance(value, (int, float)) or not np.isclose(
                    value,
                    float(reference[f"{field_name}_{expected}_{unit}"]),
                    rtol=1e-12,
                    atol=1e-10,
                ):
                    raise ValueError(
                        f"Frozen model probe support changed: {field_name}/{label}_{unit}"
                    )
    path = out / f"{field_name}.npy"
    with path.open("xb") as handle:
        np.save(handle, field, allow_pickle=False)
    return (
        sample,
        probes,
        counts,
        dict(
            file=path.name,
            sha256=digest(path),
            shape=field.shape,
            finite=int(finite.sum()),
            dtype="float64",
            units="seconds",
            seed_seconds=0,
            seed=_cell(grid, *cell),
            mask_sha256=sha256(memoryview(states)).hexdigest(),
            lon_sha256=sha256(grid.lon.tobytes()).hexdigest(),
            lat_sha256=sha256(grid.lat.tobytes()).hexdigest(),
            grid_sha256=REFINEMENT_HASH if field_name == "gebco" else ETOPO_SHA256,
        ),
    )


def build(grid_root: Path, out: Path, event_id: str) -> None:
    """Solve native fields and supported alternatives; publish only to a fresh local directory."""
    local = out.resolve()
    if (
        out.exists()
        or out.is_symlink()
        or not local.is_relative_to(LOCAL_ROOT)
        or local == LOCAL_ROOT
    ):
        raise ValueError("Output must be a new directory beneath data/interim/grid-scenarios-v1")
    case = candidates().get(event_id)
    if case is None:
        raise ValueError(f"Event is not in the D-037 scenario cohort: {event_id}")
    event = case.event
    lon, lat = pixel_centres()
    outside: Mask = ~(np.isfinite(lon) & np.isfinite(lat))
    samples: dict[str, Sample] = {}
    probes: dict[str, FloatArray] = {}
    totals: dict[str, Row] = {}
    fields: dict[str, dict[str, object]] = {}
    excludes: dict[str, str] = {}
    reference = case.reference if case.cohort == "ih" else None

    def measure(grid: BathymetryGrid, states: States, cell: Cell, name: str) -> None:
        samples[name], probes[name], totals[name], fields[name] = _measure(
            grid,
            states,
            cell,
            out,
            name,
            lon,
            lat,
            reference if name in ("etopo", "gebco") else None,
        )

    gebco = load_bathymetry(grid_root, 6)
    gcell = case.locate(gebco, "gebco")
    out.mkdir(exist_ok=False, parents=True)
    measure(gebco, _states(gebco), gcell, "gebco")
    del gebco
    native = load_etopo(grid_root)
    base = case.locate(native, "etopo")
    native_states = _states(native)
    north, north_state = north_seed(native, base)
    north_evidence: dict[str, object] = dict(state=north_state, base=_cell(native, *base))
    if base[0] + 1 < native.lat.size:
        shifted = _cell(native, base[0] + 1, base[1])
        north_evidence.update(
            candidate=shifted,
            shift_m=float(
                haversine_m(
                    native.lon[base[1]],
                    native.lat[base[0]],
                    native.lon[base[1]],
                    native.lat[base[0] + 1],
                )
            ),
        )
    measure(native, native_states, base, "etopo")
    if north is None:
        excludes["source"] = f"north_cell_{north_state}"
    else:
        measure(native, native_states, north, "source")
        if fields["source"]["sha256"] == fields["etopo"]["sha256"]:
            raise ValueError("North-source and base fields must be independently solved")
    coarse, scale_states = coarsen(native)
    del native, native_states
    block = base[0] // BLOCK, base[1] // BLOCK
    scale_state = int(scale_states[block])
    if (scale_state != WET) != (event_id in SCALE_HOLDS):
        raise ValueError(f"Source-block status differs from the reviewed 29+3 cases: {event_id}")
    if scale_state == WET:
        if source_cell(coarse, event["longitude"], event["latitude"]) != block:
            raise ValueError("Coarse grid moved the catalog seed outside its native source block")
        measure(coarse, scale_states, block, "scale")
    else:
        excludes["scale"] = f"source_block_{STATE_NAMES[scale_state]}"

    pairs: dict[str, dict[str, object]] = {}
    coverage: list[Row] = []
    a, g = samples["etopo"], samples["gebco"]
    area = probe_axes()[2]
    for pair, key in (("product", "gebco"), ("scale", "scale"), ("source", "source")):
        row: Row = dict(event_id=event_id, pair=pair, status="supported", reason=None)
        if key not in samples:
            coverage.append(row | dict(status="held", reason=excludes[pair]))
            continue
        b = samples[key]
        state, stats = screen(a, b, g, outside)
        records = encode(a.seconds, b.seconds, a.depth, b.depth, state)
        path = out / f"{event_id}.{pair}.bin"
        with path.open("xb") as handle:
            handle.write(records.tobytes(order="C"))
        pairs[pair] = dict(
            file=path.name,
            byte_length=path.stat().st_size,
            sha256=digest(path),
            a_field="etopo",
            b_field=key,
            state_counts={name: stats[f"display_{name}"] for name in STATE_CODES},
        )
        row.update(stats)
        for side, field_key in (("a", "etopo"), ("b", key)):
            row.update({f"{side}_{name}": value for name, value in totals[field_key].items()})
        row.update(summarize(probes["etopo"], probes[key], area))
        coverage.append(row)
    coverage_path = out / "coverage.csv"
    write_table(coverage_path, coverage)
    index = dict(
        schema_version=1,
        width=WIDTH,
        height=HEIGHT,
        pairs=pairs,
        fields=fields,
        cohort=case.cohort,
        event=dict(
            id=event_id,
            origin_utc=event["origin_time_utc"],
            latitude=event["latitude"],
            longitude=event["longitude"],
        ),
        time_zero="catalog_origin_hypothetical_point_source",
        exclusions=excludes,
        north_seed=north_evidence,
        scale_seed=dict(state=STATE_NAMES[scale_state], **_cell(coarse, *block)),
        source_reference={k: v for k, v in case.reference.items() if "_source_" in k},
        input_sha256={path.relative_to(ROOT).as_posix(): pin for path, pin in INPUTS.items()},
        coverage=dict(file=coverage_path.name, sha256=digest(coverage_path)),
        record=dict(
            stride_bytes=RECORD.itemsize, state_codes=STATE_CODES, byte_order="little-endian"
        ),
        projection=dict(crs=DISPLAY_CRS, pixel_size_m=20000, row_order="north-first; west-to-east"),
        limits=dict(
            selected_horizon_seconds=HORIZON_SECONDS, maximum_spread_seconds=GAP_BOUNDS[-1]
        ),
    )
    with (out / "index.json").open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(index, sort_keys=True, indent=2, allow_nan=False) + "\n")


def main() -> None:
    """Run one case; require explicit paths and an exact frozen event ID."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grid-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--event", required=True)
    args = parser.parse_args()
    build(args.grid_root, args.out, args.event)


if __name__ == "__main__":
    main()
