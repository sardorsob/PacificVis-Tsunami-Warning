"""Add D-037 starting-cell sensitivity to the eight retained D-036 controls."""

import argparse
import csv
import json
from hashlib import sha256
from pathlib import Path
from typing import Any

import numpy as np

from analysis.story.atlas import DISPLAY_CRS
from analysis.story.bathymetry import BathymetryGrid, FloatArray, haversine_m, load_bathymetry
from analysis.story.historical_relief import load_etopo
from scripts.story.audit_grid_pairs import (
    PRODUCTS,
    _field_counts,  # pyright: ignore[reportPrivateUsage]
    _receipts,  # pyright: ignore[reportPrivateUsage]
    _require_digest,  # pyright: ignore[reportPrivateUsage]
    _validate_axes,  # pyright: ignore[reportPrivateUsage]
)
from scripts.story.export_grid_pairs import (
    COAST,
    GAP_BOUNDS,
    PLAYBACK,
    PLAYBACK_SHA256,
    RECORD,
    STATE_CODES,
    Mask,
    Sample,
    States,
    check_source,
    encode,
    load_scale,
    open_spread,
    sample_grid,
    screen,
)
from scripts.story.grid_scenarios import (
    Cell,
    _cell,  # pyright: ignore[reportPrivateUsage]
    _measure,  # pyright: ignore[reportPrivateUsage]
    _states,  # pyright: ignore[reportPrivateUsage]
    north_seed,
)
from scripts.story.preview_tsusy import HEIGHT, WIDTH, pixel_centres, verified
from scripts.story.retain_travel import FIELDS, ROOT, STORY, cohort, digest
from scripts.story.travel_pixels import encode as encode_playback
from scripts.story.travel_probes import HORIZON_SECONDS

LOCAL_ROOT = ROOT / "data/interim/grid-north-v1"
LEGACY_ROOT = ROOT / "data/interim/scale-v1"
LEGACY_INDEX = STORY / "grid-sensitivity-v1"
PILOT = "us10006jbi"
# Same immutable D-036 receipts used by the local grid route.
LEGACY_PINS = {
    PILOT: "6d89e0eb3690ef4700fe3714fe64ef83b87ae552ad86d15f351b252806a2458e",
    "usc000f40j": "c9147a6f332ad8f2e3830c3700c7f3a55c4f5c22f433e6b671e8d5ae5d196484",
    "usp0008mdk": "9d4c84d9c49f123340b390db39213ef92a0696318269b48980ad34a9297fafec",
    "usp000d3ka": "4c13ade4c2866a3473509a126421c6bf018fb3533de82721300d4594c2dd7476",
    "usp000d3mb": "40a98638341a5ef45a694ca228a706004e2662cccaa12e6bc5c8efc919fdcc00",
    "usp000dt25": "1ac182801964c0b3b6fc93cad48858f212202f06b9b8f66af311350901d2b344",
    "usp000j3mq": "ca4ce0e1ca9dc0a87765d3ebae359ca10a6c10e67557094bca8fd6f88d1b2054",
    "usp000jeag": "f47c72c14f1495d9e2e76f39eae5e734b7d9f0715c0f3ff38ce2326948c2afab",
}


def legacy_index(event_id: str, event: dict[str, str]) -> dict[str, Any]:
    """Read the reviewed legacy receipt and join on exact identity and registration."""
    directory = LEGACY_INDEX if event_id == PILOT else LEGACY_INDEX / event_id
    index: dict[str, Any] = json.loads(verified(directory / "index.json", LEGACY_PINS[event_id]))
    if index["event"] != dict(
        id=event_id,
        origin_utc=event["origin_utc"],
        longitude=float(event["longitude"]),
        latitude=float(event["latitude"]),
    ):
        raise ValueError(f"D-036 event identity mismatch: {event_id}")
    return index


def retained_sample(
    grid: BathymetryGrid,
    states: States,
    key: str,
    event: dict[str, str],
    receipt: dict[str, str],
    lon: FloatArray,
    lat: FloatArray,
) -> tuple[Sample, Cell]:
    """Load the original elapsed seconds only after checking native source and field pins."""
    row, col = (int(event[f"{key}_source_{axis}"]) for axis in ("row", "col"))
    check_source(grid, event, receipt, (row, col))
    path = FIELDS / f"{event['event_id']}-{key}.npy"
    _field_counts(path, np.isfinite(grid.elevation_m) & (grid.elevation_m < 0), row, col, receipt)
    sample, _, _ = sample_grid(
        grid, np.load(path, mmap_mode="r", allow_pickle=False), states, lon, lat
    )
    return sample, (row, col)


def pair_bytes(a: Sample, b: Sample, gebco: Sample, outside: Mask) -> tuple[bytes, dict[str, int]]:
    """Apply the original screen and serialize v1 projected-grid records."""
    state, stats = screen(a, b, gebco, outside)
    payload = encode(a.seconds, b.seconds, a.depth, b.depth, state).tobytes(order="C")
    return payload, {name: int(stats[f"display_{name}"] or 0) for name in STATE_CODES}


def verify_legacy_pair(
    event_id: str, pair: str, payload: bytes, counts: dict[str, int], expected: dict[str, Any]
) -> None:
    """Require replay and stored bytes to match the existing reviewed payload pin."""
    file = f"{event_id}.{pair}.bin"
    pin = expected["sha256"]
    if (
        expected["file"] != file
        or expected["byte_length"] != len(payload)
        or pin != sha256(payload).hexdigest()
        or counts != expected["state_counts"]
    ):
        raise ValueError(f"D-036 replay mismatch: {file}")
    _require_digest(LEGACY_ROOT / "approved" / file, pin)


def build(grid_root: Path, out: Path) -> None:
    """Build all eight north runs in a fresh ignored directory; write the index last."""
    local = out.resolve()
    if (
        out.exists()
        or out.is_symlink()
        or local == LOCAL_ROOT
        or not local.is_relative_to(LOCAL_ROOT)
    ):
        raise ValueError("Output must be a new directory beneath data/interim/grid-north-v1")
    events = cohort()
    if events.keys() != LEGACY_PINS.keys():
        raise ValueError("Unexpected D-036 control cohort")
    receipts = _receipts(events)
    lon, lat = pixel_centres()
    outside = ~(np.isfinite(lon) & np.isfinite(lat))
    native, gebco = load_etopo(grid_root), load_bathymetry(grid_root, 6)
    for (key, _, _, _, pin), grid in zip(PRODUCTS, (gebco, native), strict=True):
        hashes = {receipts[eid, key]["axes_sha256"] for eid in events}
        if len(hashes) != 1 or any(receipts[eid, key]["grid_sha256"] != pin for eid in events):
            raise ValueError(f"Inconsistent retained grid pins: {key}")
        axes = FIELDS / f"{key}.npz"
        _require_digest(axes, hashes.pop())
        _validate_axes(axes, grid, grid.elevation_m < 0, np.isnan(grid.elevation_m))
    native_states, gebco_states = _states(native), _states(gebco)
    d034_rows = {
        row["event_id"]: row
        for row in csv.DictReader(verified(PLAYBACK, PLAYBACK_SHA256).decode().splitlines())
    }

    out.mkdir(exist_ok=False, parents=True)
    entries: list[dict[str, object]] = []
    for eid, event in sorted(events.items()):
        prior = legacy_index(eid, event)
        a, base = retained_sample(
            native, native_states, "etopo", event, receipts[eid, "etopo"], lon, lat
        )
        g, _ = retained_sample(
            gebco, gebco_states, "gebco", event, receipts[eid, "gebco"], lon, lat
        )
        north, north_state = north_seed(native, base)
        if north is None:
            raise ValueError(f"No admissible immediate north source: {eid}/{north_state}")

        coast = (a.state == COAST) | (g.state == COAST)
        _, playback = encode_playback(g.seconds[~outside], a.seconds[~outside], coast[~outside])
        playback["projected"] = int((~outside).sum())
        if (
            any(value != int(d034_rows[eid][key]) for key, value in playback.items())
            or np.count_nonzero(open_spread(a, g) <= GAP_BOUNDS[-1]) != playback["shown_60m"]
        ):
            raise ValueError(f"D-034 mask mismatch: {eid}")
        verify_legacy_pair(eid, "product", *pair_bytes(a, g, g, outside), prior["pairs"]["product"])
        scale_root = LEGACY_ROOT / ("gisborne-v2" if eid == PILOT else f"eight-v1/{eid}") / "scale"
        coarse, states, scale_field, _ = load_scale(
            scale_root, native, event, receipts[eid, "etopo"]
        )
        scale, _, _ = sample_grid(
            coarse, np.load(scale_field, mmap_mode="r", allow_pickle=False), states, lon, lat
        )
        verify_legacy_pair(eid, "scale", *pair_bytes(a, scale, g, outside), prior["pairs"]["scale"])
        del coarse, states, scale

        field_dir = out / eid
        field_dir.mkdir()
        b, _, _, field = _measure(native, native_states, north, field_dir, "source", lon, lat)
        if field["sha256"] == receipts[eid, "etopo"]["seconds_sha256"]:
            raise ValueError(f"North field repeats the reference field: {eid}")
        payload, counts = pair_bytes(a, b, g, outside)
        filename = f"{eid}.source.bin"
        with (out / filename).open("xb") as handle:
            handle.write(payload)
        print(f"{eid}: {counts['valid']} displayed cells", flush=True)
        entries.append(
            dict(
                id=eid,
                origin_utc=event["origin_utc"],
                latitude=float(event["latitude"]),
                longitude=float(event["longitude"]),
                legacy_index_sha256=LEGACY_PINS[eid],
                base_seed=_cell(native, *base),
                north_seed=_cell(native, *north),
                north_shift_m=float(
                    haversine_m(
                        native.lon[base[1]],
                        native.lat[base[0]],
                        native.lon[north[1]],
                        native.lat[north[0]],
                    )
                ),
                fields=dict(
                    etopo_sha256=receipts[eid, "etopo"]["seconds_sha256"],
                    gebco_sha256=receipts[eid, "gebco"]["seconds_sha256"],
                    north=field | dict(file=f"{eid}/source.npy"),
                ),
                pairs=dict(
                    source=dict(
                        file=filename,
                        sha256=digest(out / filename),
                        byte_length=len(payload),
                        state_counts=counts,
                    )
                ),
            )
        )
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
        events=entries,
    )
    with (out / "index.json").open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(index, sort_keys=True, indent=2, allow_nan=False) + "\n")


def main() -> None:
    """Write the D-036 north-only extension from pinned local inputs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grid-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.grid_root, args.out)


if __name__ == "__main__":
    main()
