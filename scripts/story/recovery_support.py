"""Independent geographic support and point-source tests for held events, never playback."""

import argparse
import csv
import json
from pathlib import Path
from typing import Any

import numpy as np

from analysis.story.bathymetry import (
    REFINEMENT_HASH,
    BathymetryGrid,
    FloatArray,
    load_bathymetry,
    source_cell,
)
from analysis.story.grid_gaps import summarize
from analysis.story.grid_scale import STATE_NAMES, coarsen
from analysis.story.historical_relief import ETOPO_SHA256, load_etopo
from scripts.story.benchmark_bathymetry import containing_pixels
from scripts.story.coastal_scale import measure
from scripts.story.fine_relief import FINE_PIN, load_fine
from scripts.story.grid_scenarios import CATALOG, INPUTS, MODEL_ROWS, SCALE_HOLDS
from scripts.story.preview_tsusy import verified
from scripts.story.retain_travel import MODELS, ROOT, STORY
from scripts.story.torres_depth_test import source_component
from scripts.story.travel_probes import probe_axes

COMPONENT_PIN = "d53fe07e505c4a00b2cd7e363f5f1d46124599981b9d493b5d7e21018f0f7c91"
SAMPLE_PIN = "25583130e8041545ce41bf996a17a4e9689bf551e0e93173b863d8ee1cb83c01"
BASE = ROOT / "data/interim/recovery-support-v1"
# Never project the later component onto the earlier component's clock.
TRIALS = ("official20010623203314130_33", "usp000gs2d", "usp000h2g9", "usp000h2gd", "usp0008rpa")


def catalog() -> dict[str, tuple[float, float, str]]:
    rows = csv.DictReader(verified(MODEL_ROWS, MODELS).decode().splitlines())
    result = {
        r["event_id"]: (float(r["longitude"]), float(r["latitude"]), r["origin_utc"])
        for r in rows
        if r["status"] == "dry_or_nodata_source" or r["event_id"] in SCALE_HOLDS | {"usp0008rpa"}
    }
    for e in json.loads(verified(CATALOG, INPUTS[CATALOG]))["events"]:
        if e["event_id"] in SCALE_HOLDS:
            result[e["event_id"]] = (e["longitude"], e["latitude"], e["origin_time_utc"])
    data = json.loads(verified(STORY / "compound-source-v1/receipt.json", COMPONENT_PIN))
    for group in data["groups"]:
        for c in group["components"]:
            result[c["id"]] = (c["longitude"], c["latitude"], c["catalog_origin_utc"])
    if len(result) != 16 or not set(TRIALS) <= result.keys():
        raise ValueError("Unexpected source inventory")
    return result


def offshore(grids: dict[str, BathymetryGrid]) -> dict[str, dict[str, int]]:
    """Count geographically connected file samples, never use their values to seed a wave."""
    rows = list(
        csv.DictReader(
            verified(ROOT / "data/interim/offshore-source-v1/samples.csv", SAMPLE_PIN)
            .decode()
            .splitlines()
        )
    )
    x = np.array([float(r["longitude_native"]) for r in rows])
    y = np.array([float(r["latitude_native"]) for r in rows])
    ids = np.array([r["event_id"] for r in rows])
    support: dict[str, np.typing.NDArray[np.bool_]] = {}
    for key, grid in grids.items():
        # The same open Pacific reference for every grid, independent of every tested source.
        ocean = source_component(grid.elevation_m, source_cell(grid, -160, 0))
        support[key] = ocean[containing_pixels(grid, x, y)]
    out: dict[str, dict[str, int]] = {}
    for eid in sorted({r["event_id"] for r in rows}):
        selected = ids == eid
        if selected.sum() != 400:
            raise ValueError("Expected 400 unique pinned samples per event")
        counts = {key: int((selected & mask).sum()) for key, mask in support.items()}
        both = support["etopo2"] & support["gebco2"]
        counts["both2"] = int((selected & both).sum())
        all_grids = both & support["etopo6"] & support["gebco6"]
        counts["all_four"] = int((selected & all_grids).sum())
        for threshold in (10, 25, 50):
            keep = np.array([r[f"at_least_{threshold}_percent"] == "True" for r in rows])
            counts[f"all_four_at_{threshold}pct"] = int((selected & all_grids & keep).sum())
        out[eid] = counts
    return out


def run(out: Path) -> None:
    if out.resolve() != out.absolute() or not out.resolve().is_relative_to(BASE):
        raise ValueError("Use fresh local recovery directory")
    cases = catalog()
    native = load_etopo(ROOT)
    coarse, classes = coarsen(native)
    grids = {
        "etopo2": native,
        "gebco2": load_fine(),
        "gebco6": load_bathymetry(ROOT, 6),
        "etopo6": coarse,
    }
    qa: dict[str, dict[str, dict[str, Any]]] = {}
    for name, g in grids.items():
        qa[name] = {}
        ocean = source_component(g.elevation_m, source_cell(g, -160, 0))
        for eid, (lon, lat, _origin) in cases.items():
            i, j = containing_pixels(g, np.array([lon]), np.array([lat]))
            cell = int(i[0]), int(j[0])
            value = float(g.elevation_m[cell])
            state = (
                STATE_NAMES[int(classes[cell])]
                if name == "etopo6"
                else ("missing" if not np.isfinite(value) else "wet" if value < 0 else "dry")
            )
            qa[name][eid] = dict(
                cell=cell,
                elevation_m=value if np.isfinite(value) else None,
                state=state,
                pacific=bool(ocean[cell]),
            )
        del ocean
    for eid in cases:
        for a, b in (("etopo2", "gebco2"), ("etopo6", "gebco6")):
            if qa[a][eid]["cell"] != qa[b][eid]["cell"]:
                raise ValueError("Mismatched registration")
    result: dict[str, Any] = dict(
        inputs=dict(
            components=COMPONENT_PIN,
            samples=SAMPLE_PIN,
            models=MODELS,
            catalog=INPUTS[CATALOG],
            etopo=ETOPO_SHA256,
            gebco6=REFINEMENT_HASH,
            gebco2_manifest=FINE_PIN,
        ),
        purpose="Point sensitivity only. No sequence, slump or offshore reconstruction.",
        sources=qa,
        offshore_connected=offshore(grids),
        experiments={},
    )
    out.mkdir(parents=True)
    x, y, area = probe_axes()
    for eid in TRIALS:
        lon, lat, origin = cases[eid]
        probes: dict[str, FloatArray] = {}
        fields: dict[str, dict[str, object]] = {}
        for name, g in grids.items():
            if not qa[name][eid]["pacific"]:
                continue
            cell = source_cell(g, lon, lat)
            if cell != qa[name][eid]["cell"]:
                raise ValueError("Source identity changed")
            probes[name], fields[name] = measure(
                g,
                cell,
                out / f"{eid}-{name}.npy",
                np.tile(x, len(y)),
                np.repeat(y, len(x)),
                area,
                classes if name == "etopo6" else None,
            )
            print(eid, name, flush=True)
        contrasts = {
            b + "_minus_" + a: summarize(probes[a], probes[b], area)
            for a, b in (
                ("etopo2", "gebco2"),
                ("etopo2", "gebco6"),
                ("etopo2", "etopo6"),
                ("etopo6", "gebco6"),
            )
            if a in probes and b in probes
        }
        result["experiments"][eid] = dict(
            origin_utc=origin, longitude=lon, latitude=lat, fields=fields, contrasts=contrasts
        )
    (out / "support.json").write_text(
        json.dumps(result, allow_nan=False, sort_keys=True, indent=2) + "\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=BASE / "first")
    run(parser.parse_args().out)
