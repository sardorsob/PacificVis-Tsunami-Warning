"""Local D-042 conditional column-6 support; not a physical offshore source."""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
from collections import Counter
from dataclasses import asdict, dataclass
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from typing import Literal

import numpy as np

from analysis.story.bathymetry import GEBCO_ROOT, REFINEMENT_HASH, BathymetryGrid, load_bathymetry
from analysis.story.historical_relief import ETOPO_PATH, ETOPO_SHA256, load_etopo
from scripts.story import finite_fault as ff
from scripts.story.finite_fault_formats import DISP_CELLS, DeformationPoint

COHORT = (ff.EVENTS[0], ff.EVENTS[3], ff.EVENTS[1], ff.EVENTS[2])
OUTPUT = Path("artifacts/eda/story/offshore-source-v1")
LOCAL = Path("data/interim/offshore-source-v1")
G2_MANIFEST = ff.OUTPUT / "manifest.csv"
G2_SHA256 = "7e5ec1028a16bd76db9ef0c4afef4f40e3a469adaa37c9c2d6c456ebf5d120d4"
THRESHOLDS = (10, 25, 50)
# Half of the final geographic digit of these specific pinned DISP files.
ROUNDING = Fraction(1, 20_000)
# Exclude conspicuous fill-code magnitudes (e.g. +/-999, -9999 and -32768).
# This is a conservative hold rule on these four files, not a physical unit limit.
SUSPICIOUS_ABS_MAGNITUDE = 999
GRID_RELIEF = {
    "gebco": (6, GEBCO_ROOT / "earth_gebco_06m_p.grd", REFINEMENT_HASH),
    "etopo": (2, ETOPO_PATH, ETOPO_SHA256),
}
PHYSICAL_HOLD = (
    "Legacy column-6 physical meaning, units/sign and horizontal datum are not "
    "confirmed for these versions. Sampling support and wet masks do not establish "
    "a tsunamigenic footprint, water displacement, onset or propagation."
)
type State = Literal["wet", "dry", "nodata"]
type Row = dict[str, str | int | float | bool | None]


@dataclass(frozen=True)
class Cell:
    row: int
    col: int
    elevation_m: float | None
    state: State


@dataclass(frozen=True)
class Sample:
    ratio: Fraction
    gebco: Cell
    etopo: Cell
    gebco_rounding_cell_change: bool
    etopo_rounding_cell_change: bool
    both_wet_all: bool
    both_wet_any: bool

    @property
    def both_wet(self) -> bool:
        return self.gebco.state == self.etopo.state == "wet"


def verify_grid(grid: BathymetryGrid, minutes: int) -> None:
    """Check the global cell-centre contract before sampling degrees as given."""
    cols, rows = 21_600 // minutes, 10_800 // minutes
    if (
        grid.elevation_m.shape != (rows, cols)
        or grid.lon.shape != (cols,)
        or grid.lat.shape != (rows,)
        or not np.allclose(grid.lon, -180 + (np.arange(cols) + 0.5) * minutes / 60,
                           rtol=0, atol=1e-10)
        or not np.allclose(grid.lat, -90 + (np.arange(rows) + 0.5) * minutes / 60,
                           rtol=0, atol=1e-10)
    ):
        raise ValueError("Unexpected grid registration, coordinate order, shape or spacing")


def cell_at(grid: BathymetryGrid, lon: Fraction, lat: Fraction, minutes: int) -> Cell:
    """Find the cell containing this coordinate, without snapping to water."""
    if not -90 <= lat <= 90 or not -360 <= lon <= 360:
        raise ValueError("Coordinate outside angular domain")
    # Fractions preserve shared/printed boundaries: exact interior edges go
    # to the next cell east/north. Longitude wraps only for indexing.
    col = ((lon + 180) % 360 * 60) // minutes
    row = min(((lat + 90) * 60) // minutes, len(grid.lat) - 1)
    elevation = float(grid.elevation_m[row, col])
    if not math.isfinite(elevation) or elevation == -32768:
        return Cell(row, col, None, "nodata")
    return Cell(row, col, elevation, "wet" if elevation < 0 else "dry")


def native_values(points: list[DeformationPoint], lat: float, lon: float) -> list[Fraction]:
    """Require the known support/precision; reject suspicious values instead of masking them."""
    if len(points) != DISP_CELLS or len({(p.longitude, p.latitude) for p in points}) != DISP_CELLS:
        raise ValueError("Original sample count or coordinate uniqueness changed")
    values: list[Fraction] = []
    latitudes: list[float] = []
    longitude_offsets: list[float] = []
    for p in points:
        if (
            not math.isfinite(p.latitude) or not math.isfinite(p.longitude)
            or not -90 < p.latitude < 90 or not -360 < p.longitude < 360
            or not math.isfinite(p.column6_native)
            or abs(p.column6_native) >= SUSPICIOUS_ABS_MAGNITUDE
        ):
            raise ValueError("Invalid coordinate, nonfinite or suspicious native column-6 value")
        if any((Fraction(str(x)) * 10_000).denominator != 1 for x in (p.longitude, p.latitude)):
            raise ValueError("Unexpected coordinate precision for the rounding diagnostic")
        latitudes.append(p.latitude)
        longitude_offsets.append((p.longitude - lon + 180) % 360 - 180)
        values.append(abs(Fraction(str(p.column6_native))))
    if not (
        min(latitudes) < lat < max(latitudes)
        and min(longitude_offsets) < 0 < max(longitude_offsets)
        and max(abs(y - lat) for y in latitudes) <= 15
        and max(map(abs, longitude_offsets)) <= 15
    ):
        raise ValueError("Sample box does not support the independently pinned event geography")
    if not max(values):
        raise ValueError("Relative diagnostic undefined: column-6 absolute peak is zero")
    return values


def sample(
    grids: dict[str, BathymetryGrid], point: DeformationPoint, ratio: Fraction
) -> Sample:
    """Test printed coordinate rounding, without relocating the nominal sample."""
    lon, lat = Fraction(str(point.longitude)), Fraction(str(point.latitude))

    def pair(x: Fraction, y: Fraction) -> tuple[Cell, Cell]:
        return cell_at(grids["gebco"], x, y, 6), cell_at(grids["etopo"], x, y, 2)

    g, e = pair(lon, lat)
    possibilities = [pair(lon + dx, lat + dy) for dx in (-ROUNDING, ROUNDING)
                     for dy in (-ROUNDING, ROUNDING)]
    possibilities.append((g, e))
    joint_wet = [a.state == b.state == "wet" for a, b in possibilities]
    return Sample(
        ratio, g, e,
        any((a.row, a.col) != (g.row, g.col) for a, _ in possibilities),
        any((b.row, b.col) != (e.row, e.col) for _, b in possibilities),
        all(joint_wet), any(joint_wet),
    )


def count_subset(samples: list[Sample], minimum_percent: int) -> dict[str, int]:
    """Count samples independently per threshold, including known dry and missing."""
    selected = [s for s in samples if s.ratio >= Fraction(minimum_percent, 100)]
    result = dict(
        sample_count=len(selected), both_wet=sum(s.both_wet for s in selected),
        both_wet_all_rounding=sum(s.both_wet_all for s in selected),
        both_wet_any_rounding=sum(s.both_wet_any for s in selected),
        gebco_rounding_cell_change=sum(s.gebco_rounding_cell_change for s in selected),
        etopo_rounding_cell_change=sum(s.etopo_rounding_cell_change for s in selected),
    )
    for name in ("gebco", "etopo"):
        counts = Counter(s.gebco.state if name == "gebco" else s.etopo.state for s in selected)
        result.update({f"{name}_{state}": counts[state] for state in ("wet", "dry", "nodata")})
    return result


def sample_event(
    grids: dict[str, BathymetryGrid], points: list[DeformationPoint], lat: float, lon: float
) -> list[Sample]:
    """Normalize by the full 400-point peak, not only the wet subset."""
    values = native_values(points, lat, lon)
    peak = max(values)
    return [sample(grids, p, value / peak) for p, value in zip(points, values, strict=True)]


def registration(
    product: ff.Product, grids: dict[str, BathymetryGrid], model: dict[str, str]
) -> dict[str, Cell]:
    """Confirm the fixed epicenter and both containing cells against the model ledger."""
    if model["event_id"] != product.event_id or model["status"] != "dry_or_nodata_source":
        raise ValueError("Expected D-042 dry/NoData reference event")
    evidence = {
        name: cell_at(
            grids[name], Fraction(model["longitude"]), Fraction(model["latitude"]), minutes,
        )
        for name, (minutes, _, _) in GRID_RELIEF.items()
    }
    for name, cell in evidence.items():
        if (cell.row, cell.col, cell.elevation_m) != (
            int(model[f"{name}_source_row"]),
            int(model[f"{name}_source_col"]),
            float(model[f"{name}_source_elevation_m"]),
        ):
            raise ValueError(f"Pinned epicenter registration changed: {product.event_id} / {name}")
    if all(c.state == "wet" for c in evidence.values()):
        raise ValueError("Cohort contains an event with two wet reference cells")
    return evidence


def table(rows: list[Row]) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def write_report(root: Path, rows: list[Row]) -> None:
    doc = [
        "# Offshore sample support", "",
        "The four dry-source cases remain held as physical scenarios. This audit asks "
        "whether sample coordinates from the archived USGS files fall in wet cells on "
        "both bathymetry grids. It does not find a replacement epicenter.", "",
        "Each threshold selects by absolute column 6 divided by its absolute maximum "
        "over all 400 original samples, before any wet mask. Column 6 is a file value, "
        "not a verified physical variable. Counts are samples, not areas or observations.", "",
        "| Event | Threshold | Selected | Both wet | Both wet across rounding variants |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        doc.append(
            f"| {row['label']} | {row['minimum_percent']}% | {row['sample_count']} | "
            f"{row['both_wet']} | {row['both_wet_all_rounding']}–"
            f"{row['both_wet_any_rounding']} |"
        )
    doc.extend([
        "", "The rounding range tests half the final printed coordinate digit on each "
        "axis. It does not bound unknown datum or offshore location error. Assignment "
        "uses containing cells on GEBCO 2025 (6′) and ETOPO2v2c (2′); no interpolation, "
        "relocation, reshaping, open-ocean connectivity or simulation was applied. "
        "A wet cell on these grids is not validation of the true shoreline.", "",
        "See [the summary](summary.json) for source, registration and grid receipts. "
        "The per-sample CSV is local-only and Git-ignored.", "",
        "From the primary checkout, run `.venv/bin/python -m scripts.story.offshore_source "
        "--grid-root /path/to/checkout/with/pinned/grids`. This reads cached USGS assets "
        "and grid files without downloading anything.", "",
    ])
    ff.atomic_write(ff.safe_path(root, OUTPUT / "report.md"), "\n".join(doc).encode("utf-8"))


def run(root: Path, grid_root: Path) -> None:
    """Write aggregate evidence and an ignored row-by-row registration receipt."""
    grids = {"gebco": load_bathymetry(grid_root, 6), "etopo": load_etopo(grid_root)}
    for name, (minutes, _, _) in GRID_RELIEF.items():
        verify_grid(grids[name], minutes)
    inputs = ff.rows(ff.safe_path(root, G2_MANIFEST), G2_SHA256)
    models = ff.rows(ff.safe_path(root, ff.MODELS), ff.MODELS_SHA)
    products = {item.event_id: item for item, _ in ff.inventory(root)}
    results: list[Row] = []
    local_rows: list[Row] = []
    summary_events: dict[str, object] = {}
    for eid in COHORT:
        (model,) = (row for row in models if row["event_id"] == eid)
        (meta,) = (row for row in inputs if row["event_id"] == eid and row["asset"] == ff.DISP)
        product = products[eid]
        if (
            meta["usable_for"] != "relative_column6_sensitivity"
            or meta["product_id"] != product.product_id
            or meta["publisher_sha256"] != meta["sha256"]
        ):
            raise ValueError(f"Missing reviewed G2 column-6 receipt: {eid}")
        control = registration(product, grids, model)
        points = ff.load_deformation(root, eid)
        samples = sample_event(grids, points, product.reference_lat, product.reference_lon)
        overview = count_subset(samples, 0)
        for percent in THRESHOLDS:
            results.append({
                "event_id": eid, "label": product.label, "minimum_percent": percent,
                **count_subset(samples, percent),
            })
        summary_events[eid] = {
            "label": product.label, "origin_utc": product.origin_utc,
            "point_reference": {name: asdict(cell) for name, cell in control.items()},
            "archive_sha256": product.archive_sha256, "product_id": product.product_id,
            "product_url": meta["url"], "disp_sha256": meta["sha256"],
            "native_coordinate_support": {
                "latitude_min_deg": min(p.latitude for p in points),
                "latitude_max_deg": max(p.latitude for p in points),
                "longitude_min_deg": min(p.longitude for p in points),
                "longitude_max_deg": max(p.longitude for p in points),
            },
            "all_samples": overview, "diagnostic_status": "conditional_numeric_support_only",
            "physical_status": "held", "physical_hold_reason": PHYSICAL_HOLD,
        }
        for index, (point, s) in enumerate(zip(points, samples, strict=True), 1):
            local_rows.append({
                "event_id": eid, "source_line": index,
                "longitude_native": point.longitude, "latitude_native": point.latitude,
                "column6_native": point.column6_native, "ratio": float(s.ratio),
                **{f"at_least_{pct}_percent": s.ratio >= Fraction(pct, 100) for pct in THRESHOLDS},
                "gebco_row": s.gebco.row, "gebco_col": s.gebco.col,
                "gebco_elevation_m": s.gebco.elevation_m, "gebco_state": s.gebco.state,
                "etopo_row": s.etopo.row, "etopo_col": s.etopo.col,
                "etopo_elevation_m": s.etopo.elevation_m, "etopo_state": s.etopo.state,
                "both_wet": s.both_wet, "both_wet_all_rounding": s.both_wet_all,
                "both_wet_any_rounding": s.both_wet_any,
                "gebco_rounding_cell_change": s.gebco_rounding_cell_change,
                "etopo_rounding_cell_change": s.etopo_rounding_cell_change,
            })
    receipt = table(local_rows)
    summary = {
        "schema_version": 1,
        "scope": "local_only_no_redistribution",
        "sources": {ff.MODELS.as_posix(): ff.MODELS_SHA, G2_MANIFEST.as_posix(): G2_SHA256},
        "grids": {
            name: {"minutes": minutes, "path_under_grid_root": path.as_posix(), "sha256": digest}
            for name, (minutes, path, digest) in GRID_RELIEF.items()
        },
        "method": {
            "column6": "relative file-value test only: abs(value) / max(abs(value)) before masking",
            "threshold_percent_inclusive": THRESHOLDS,
            "unit_of_count": "original geographic sample (not area or unique raster cells)",
            "native_horizontal_datum": "unknown; nominal alignment by stated geographic axes",
            "wet": "finite cell elevation strictly below zero (not necessarily ocean-connected)",
            "rounding_degrees": float(ROUNDING),
            "rounding_semantics": (
                "Nominal coordinate plus the four corners of a closed rectangle "
                "with half a printed digit per axis. The aligned 6' and 2' grids and "
                "sub-cell perturbation bound produce all candidate adjacent cell pairs. "
                "This is not an estimate of datum or true source-location uncertainty."
            ),
            "guard": f"hold if abs(column6) >= {SUSPICIOUS_ABS_MAGNITUDE} (suspected fill)",
        },
        "events": summary_events,
        "local_sample_receipt": (LOCAL / "samples.csv").as_posix(),
        "local_sample_receipt_sha256": sha256(receipt).hexdigest(),
    }
    ff.atomic_write(ff.safe_path(root, LOCAL / "samples.csv"), receipt)
    ff.atomic_write(ff.safe_path(root, OUTPUT / "coverage.csv"), table(results))
    ff.atomic_write(
        ff.safe_path(root, OUTPUT / "summary.json"),
        (json.dumps(summary, indent=2, sort_keys=True) + "\n").encode("utf-8"),
    )
    write_report(root, results)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grid-root", type=Path, required=True)
    args = parser.parse_args()
    run(Path(__file__).resolve().parents[2], args.grid_root.resolve())
    print(f"Conditional offshore support: {OUTPUT.as_posix()}/report.md")


if __name__ == "__main__":
    main()
