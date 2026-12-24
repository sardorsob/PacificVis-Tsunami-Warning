"""Inventory four held earthquake sequences and run two component-only point scenarios."""

import argparse
import csv
import json
from datetime import UTC, datetime, timedelta
from math import isfinite
from pathlib import Path
from typing import Any

import numpy as np

from analysis.story.bathymetry import BathymetryGrid, FloatArray, haversine_m, load_bathymetry
from analysis.story.grid_gaps import summarize
from analysis.story.grid_scale import BLOCK, STATE_NAMES, coarsen
from analysis.story.historical_relief import load_etopo
from scripts.story.benchmark_bathymetry import containing_pixels
from scripts.story.export_grid_pairs import Sample, screen
from scripts.story.grid_scenarios import (
    _cell,  # pyright: ignore[reportPrivateUsage]
    _measure,  # pyright: ignore[reportPrivateUsage]
    _states,  # pyright: ignore[reportPrivateUsage]
    north_seed,
)
from scripts.story.preview_tsusy import pixel_centres, verified
from scripts.story.retain_travel import ROOT, STORY
from scripts.story.travel_probes import probe_axes

LOCAL_ROOT = ROOT / "data/interim/compound-source-v1"
COVERAGE = STORY / "contour-coverage/2026-12-16__1704__contour-coverage__84125d5/coverage.csv"
COVERAGE_PIN = "1de5168133799cd86134355648422c6af07f1c75ba957f3a73023b361a3336ea"
FINITE = STORY / "finite-fault-v1/manifest.csv"
FINITE_PIN = "7e5ec1028a16bd76db9ef0c4afef4f40e3a469adaa37c9c2d6c456ebf5d120d4"
EVENT_PINS = {
    "usp0007jcu": "9e711b8d3d956f1f73deee19d8f89cc446f8a8469ea7ddd74020f7a87e5f4ffc",
    "usp0007jfz": "d36290d014c40ad6588c2cde32b1a11236906918976a05c2fa302ff6e6dd66a7",
    "usp000gs2d": "47e0b5c068ba09e92067209cbda52134af55da0256a1b60c494dc855e50cd049",
    "usp000gs3t": "ec37340ce1ff78fdcf3512097b542ab3006b5847f97307a45b460ab480a53dd6",
    "usp000h2g9": "697d644c48621b70e97a3991b9a02796ffeda76a4aef597fc315aedeb6c2ab33",
    "usp000h2gd": "1545c8fad3c1820612b1030d102e4d9279a028823b24c3ca5a87f82288cf3c75",
    "usp000h5nd": "148f22f7a430cdf03d1b7c35c652137c910aa31872377b0d26d9bd1b208bd13e",
    "usp000h5np": "506a198265af20160593dae7850be59f2e7d02fb62b613bd30951cb06f33b181",
}
SCENARIOS = frozenset({"usp0007jcu", "usp000h5np"})
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
EVIDENCE = {
    "usp0007jcu": (
        "https://nctr.pmel.noaa.gov/andreanov960610.html",
        "NOAA NCTR",
        "NOAA attributes the Andreanov tsunami to the 04:03 Mw 7.9 event; "
        "tide gauges and bottom-pressure records support the event account, "
        "not station picks here.",
        "1996-06-10T04:03:36Z",
        -177.588,
        51.593,
    ),
    "usp000gs2d": (
        "https://link.springer.com/article/10.1007/s00024-010-0220-z",
        "Fujii, Satake and Nishimae (2011), sections 1 and 3.2",
        "Waveform inversion modeled the first shock only; second-shock tsunami phases overlap "
        "the first and were not separable for a second fault model.",
        "2009-01-03T19:43:50Z",
        132.886,
        -0.408,
    ),
    "usp000gs3t": (
        "https://link.springer.com/article/10.1007/s00024-010-0220-z",
        "Fujii, Satake and Nishimae (2011), sections 1 and 3.2",
        "The paper lists the second shock and discusses overlap, but does not resolve second-"
        "component arrivals or fit a separate fault model.",
        "2009-01-03T22:33:40Z",
        133.361,
        -0.707,
    ),
    "usp000h2g9": (
        "https://nctr.pmel.noaa.gov/vanuatu20091007/",
        "NOAA NCTR",
        "First of two NOAA-attributed tsunamis; DART 55012 inversion distinguishes two waves, "
        "and NOAA's MOST results simulate both together.",
        "2009-10-07T22:03:14Z",
        166.510,
        -13.006,
    ),
    "usp000h2gd": (
        "https://nctr.pmel.noaa.gov/vanuatu20091007/",
        "NOAA NCTR",
        "Second of two NOAA-attributed tsunamis; stronger source in NOAA's DART inversion, "
        "not a new independently timed station replay.",
        "2009-10-07T22:18:51Z",
        166.382,
        -12.517,
    ),
    "usp000h5np": (
        "https://nctr.pmel.noaa.gov/solomon20100103/",
        "NOAA NCTR",
        "NOAA attributes the tsunami to the 22:36 Mw 7.1 event, with DART 55023/55012 records "
        "and Honiara reporting; MOST inferred a source from DART, not a catalog point.",
        "2010-01-03T22:36:28Z",
        157.370,
        -8.800,
    ),
}


def pinned(path: Path, pin: str) -> bytes:
    """Open a fixed project input without an aliased path."""
    if path.resolve() != path:
        raise ValueError(f"Unexpected input path: {path.name}")
    return verified(path, pin)


def source_event(eid: str) -> dict[str, Any]:
    """Read the exact catalog feature, with native magnitude type and millisecond UTC."""
    archive = "compound-v1" if eid == "usp000h5nd" else "screen-v1"
    path = ROOT / "data/raw/usgs" / archive / f"{eid}.geojson"
    feature = json.loads(pinned(path, EVENT_PINS[eid]))
    prop = feature["properties"]
    geom = feature["geometry"]
    x, y, z = geom["coordinates"]
    if (
        feature["type"] != "Feature"
        or feature["id"] != eid
        or geom["type"] != "Point"
        or type(prop["time"]) is not int
        or not (-180 <= x <= 180 and -90 <= y <= 90)
        or not (isfinite(z) and isfinite(prop["mag"]))
    ):
        raise ValueError(f"Invalid catalog component: {eid}")
    return dict(
        id=eid,
        longitude=x,
        latitude=y,
        earthquake_depth_km=z,
        magnitude=prop["mag"],
        magnitude_type=prop["magType"],
        epoch_milliseconds=prop["time"],
        catalog_origin_utc=(EPOCH + timedelta(milliseconds=prop["time"]))
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z"),
        catalog_url=prop["url"],
        catalog_archive=path.relative_to(ROOT).as_posix(),
        catalog_sha256=EVENT_PINS[eid],
    )


def chronology() -> list[dict[str, Any]]:
    """Keep contour-screen grouping intact and record attribution separately from identity."""
    coverage = csv.DictReader(pinned(COVERAGE, COVERAGE_PIN).decode().splitlines())
    products = list(csv.DictReader(pinned(FINITE, FINITE_PIN).decode().splitlines()))
    groups: list[dict[str, Any]] = []
    seen: list[str] = []
    for row in coverage:
        if row["component_scope"] != "compound_unresolved":
            continue
        components = sorted(
            (source_event(eid) for eid in row["component_event_ids"].split(";")),
            key=lambda event: event["epoch_milliseconds"],
        )
        anchor = next(e for e in components if e["id"] == row["event_id"])
        if (
            len(components) != 2
            or anchor["catalog_origin_utc"] != row["origin_utc"]
            or any(anchor[axis] != float(row[axis]) for axis in ("latitude", "longitude"))
            or components[0]["epoch_milliseconds"] >= components[1]["epoch_milliseconds"]
        ):
            raise ValueError(f"Compound group does not match held row: {row['event_id']}")
        for event in components:
            eid = event["id"]
            seen.append(eid)
            event["offset_from_first_component_s"] = (
                event["epoch_milliseconds"] - components[0]["epoch_milliseconds"]
            ) / 1000
            event["component_scenario_authorized"] = eid in SCENARIOS
            event["publication_or_replay_status"] = "held"
            event["finite_fault_product_ids"] = sorted(
                {
                    asset["product_id"]
                    for asset in products
                    if asset["event_id"] == eid
                    and asset["archive_sha256"] == event["catalog_sha256"]
                    and asset["usable"] == "True"
                }
            )
            if eid in EVIDENCE:
                url, source, finding, origin, lon, lat = EVIDENCE[eid]
                delta = datetime.fromisoformat(origin) - datetime.fromisoformat(
                    event["catalog_origin_utc"]
                )
                event["attribution"] = dict(
                    url=url,
                    source=source,
                    finding=finding,
                    reported_origin_utc=origin,
                    reported_longitude=lon,
                    reported_latitude=lat,
                    reported_minus_catalog_origin_s=delta.total_seconds(),
                )
            else:
                event["attribution"] = dict(
                    finding="Not separately attributed by the sequence's NOAA event page; "
                    "no inference of absence.",
                    url=EVIDENCE[row["event_id"]][0],
                )
            if eid == "usp000h5nd":
                event["catalog_retrieved_date"] = "2026-12-24"
                event["catalog_retrieval_url"] = (
                    "https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson&eventid=usp000h5nd"
                )
        groups.append(
            dict(
                label=row["label"],
                anchor_event_id=row["event_id"],
                archive_static_map=row["static_map_url"] or None,
                archive_static_map_status=row["static_map_link_status"],
                sequence_status="compound_unresolved",
                components=components,
            )
        )
    if len(groups) != 4 or len(seen) != 8 or set(seen) != EVENT_PINS.keys():
        raise ValueError("Unexpected held compound cohort")
    return groups


def eligibility(
    native: BathymetryGrid,
    gebco: BathymetryGrid,
    coarse: BathymetryGrid,
    scale_state: np.ndarray[tuple[int, ...], np.dtype[np.uint8]],
    lon: float,
    lat: float,
) -> dict[str, Any]:
    """Check containing seeds, exact north cell and the same aligned 3×3 block."""

    def containing(grid: BathymetryGrid) -> tuple[int, int]:
        rows, cols = containing_pixels(grid, np.array([lon]), np.array([lat]))
        return int(rows[0]), int(cols[0])

    a, g = containing(native), containing(gebco)
    block = a[0] // BLOCK, a[1] // BLOCK
    if block != containing(coarse):
        raise ValueError("Coarse seed moved away from the native catalog block")
    n, status = north_seed(native, a)
    grid_cells = {"etopo": (native, a), "gebco": (gebco, g), "scale": (coarse, block)}
    evidence = {name: _cell(grid, *cell) for name, (grid, cell) in grid_cells.items()}
    for name, (grid, cell) in grid_cells.items():
        z = grid.elevation_m[cell]
        evidence[name]["state"] = "missing" if not np.isfinite(z) else "wet" if z < 0 else "dry"
    evidence["scale"]["state"] = STATE_NAMES[int(scale_state[block])]
    evidence["source"] = _cell(native, a[0] + 1, a[1]) if a[0] + 1 < native.lat.size else {}
    evidence["source"]["state"] = status
    evidence["source"]["candidate_seed_distance_m"] = (
        None
        if n is None
        else float(
            haversine_m(native.lon[a[1]], native.lat[a[0]], native.lon[n[1]], native.lat[n[0]])
        )
    )
    for cell in evidence.values():
        cell["eligible_with_etopo_reference"] = cell["state"] == evidence["etopo"]["state"] == "wet"
    return evidence


def build(grid_root: Path, out: Path) -> None:
    """Write raw fields only in a new ignored run and aggregate findings in one receipt."""
    out = out.absolute()
    if (
        out.exists()
        or out.resolve() != out
        or out == LOCAL_ROOT
        or not out.is_relative_to(LOCAL_ROOT)
    ):
        raise ValueError("Expected a new directory beneath data/interim/compound-source-v1")
    groups = chronology()
    native, gebco = load_etopo(grid_root), load_bathymetry(grid_root, 6)
    coarse, scale_state = coarsen(native)
    native_state = _states(native)
    grids = dict(
        etopo=(native, native_state),
        gebco=(gebco, _states(gebco)),
        source=(native, native_state),
        scale=(coarse, scale_state),
    )
    lon, lat = pixel_centres()
    outside = ~(np.isfinite(lon) & np.isfinite(lat))
    area = probe_axes()[2]
    out.mkdir(parents=True, exist_ok=False)
    for group in groups:
        for event in group["components"]:
            eid = event["id"]
            cells = eligibility(
                native, gebco, coarse, scale_state, event["longitude"], event["latitude"]
            )
            event["point_eligibility"] = cells
            if eid not in SCENARIOS:
                continue
            if not cells["gebco"]["eligible_with_etopo_reference"]:
                raise ValueError(f"Approved component lacks exact native seed: {eid}")
            event_dir = out / eid
            event_dir.mkdir()
            samples: dict[str, Sample] = {}
            probes: dict[str, FloatArray] = {}
            fields: dict[str, object] = {}
            for name, (grid, state) in grids.items():
                cell = cells[name]
                if not cell["eligible_with_etopo_reference"]:
                    continue
                sample, probe, _, field = _measure(
                    grid, state, (cell["row"], cell["col"]), event_dir, name, lon, lat
                )
                samples[name], probes[name] = sample, probe
                fields[name] = field | {"file": f"{eid}/{name}.npy"}
            pairs: dict[str, object] = {}
            for kind, name in (("product", "gebco"), ("scale", "scale"), ("source", "source")):
                if name in samples:
                    _, stats = screen(samples["etopo"], samples[name], samples["gebco"], outside)
                    pairs[kind] = dict(
                        status="calculated",
                        d034_projected_counts=stats,
                        unfiltered_probes=summarize(probes["etopo"], probes[name], area),
                    )
                else:
                    pairs[kind] = dict(status="held", reason=cells[name]["state"])
            event["point_scenario"] = dict(
                status="hypothetical_component_only",
                time_zero_utc=event["catalog_origin_utc"],
                fields=fields,
                pairs=pairs,
            )
            print(f"{eid}: {', '.join(fields)} fields solved", flush=True)
    receipt = dict(
        schema_version=1,
        coverage_sha256=COVERAGE_PIN,
        finite_fault_manifest_sha256=FINITE_PIN,
        groups=groups,
        probe_contract="1 degree strata; +0.55 degree centers; spherical km²",
        method="D037 periodic longitude four-neighbor FMM; never relocate; not sequence simulation",
    )
    with (out / "receipt.json").open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(receipt, sort_keys=True, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grid-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.grid_root, args.out)
