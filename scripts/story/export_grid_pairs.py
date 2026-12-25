"""Export audited local-only grid diagnostics; never stage or serve the payloads."""

import argparse
import csv
import json
from dataclasses import dataclass
from math import isclose
from pathlib import Path
from shutil import disk_usage

import numpy as np
from numpy.typing import NDArray

from analysis.story.atlas import DISPLAY_CRS
from analysis.story.bathymetry import (
    EARTH_RADIUS_M,
    GRAVITY_M_S2,
    BathymetryGrid,
    FloatArray,
    haversine_m,
    load_bathymetry,
    source_cell,
)
from analysis.story.grid_gaps import summarize
from analysis.story.grid_scale import DRY, MISSING, MIXED, STATE_NAMES, WET, coarsen
from analysis.story.historical_relief import load_etopo
from scripts.story.audit_grid_gaps import PILOT_EVENT, probe_product
from scripts.story.audit_grid_pairs import (
    FIELD_RECEIPTS_SHA256,
    PRODUCTS,
    _field_counts,  # pyright: ignore[reportPrivateUsage]
    _receipts,  # pyright: ignore[reportPrivateUsage]
    _require_digest,  # pyright: ignore[reportPrivateUsage]
    _validate_axes,  # pyright: ignore[reportPrivateUsage]
)
from scripts.story.benchmark_bathymetry import Row, coastal_pixels, containing_pixels, write_table
from scripts.story.preview_tsusy import HEIGHT, WIDTH, pixel_centres
from scripts.story.retain_travel import FIELDS, INVENTORY, MODELS, ROOT, STORY, cohort, digest
from scripts.story.travel_pixels import encode as encode_playback
from scripts.story.travel_probes import HORIZON_SECONDS, probe_axes

type Mask = NDArray[np.bool_]
type States = NDArray[np.uint8]
VALID, LAND, OUTSIDE, NO_DATA, COAST, DISCONNECTED, HORIZON, SPREAD = range(8)
STATE_CODES = {
    "valid": VALID,
    "land": LAND,
    "outside": OUTSIDE,
    "missing": NO_DATA,
    "mixed_or_coast": COAST,
    "disconnected": DISCONNECTED,
    "beyond_horizon": HORIZON,
    "excess_spread": SPREAD,
}
RECORD = np.dtype(
    [
        ("a_seconds", "<u4"),
        ("b_seconds", "<u4"),
        ("a_depth_m", "<u2"),
        ("b_depth_m", "<u2"),
        ("state", "u1"),
        ("flags", "u1"),
    ]
)
GAP_BOUNDS = (300, 900, 1800, 3600)
PLAYBACK = STORY / "travel-time-v1/pixels.csv"
PLAYBACK_SHA256 = "bfd5350c3f5093f274982141fb4997fbf40af42a49b0332475470b95923906fb"
LOCAL_ROOT = ROOT / "data/interim/scale-v1"


@dataclass(frozen=True)
class Sample:
    """Unrounded elapsed times, positive depths, and individual display exclusions."""

    seconds: FloatArray
    depth: FloatArray
    state: States


def encode(
    a: FloatArray, b: FloatArray, ad: FloatArray, bd: FloatArray, state: States
) -> NDArray[np.void]:
    """Serialize a mask-aligned pair without exposing masked numerics."""
    if any(x.shape != state.shape for x in (a, b, ad, bd)) or np.any(state > SPREAD):
        raise ValueError("Invalid record shape or state")
    valid = state == VALID
    a, b = a[valid], b[valid]
    ad, bd = np.rint(ad[valid]), np.rint(bd[valid])
    if not (
        np.all((0 <= a) & (a <= HORIZON_SECONDS) & (0 <= b) & (b <= HORIZON_SECONDS))
        and np.all((0 < ad) & (ad <= 65535) & (0 < bd) & (bd <= 65535))
    ):
        raise ValueError("Unencodable displayed seconds or depths")
    change = b - a
    gap = np.abs(change)
    if np.any(gap > GAP_BOUNDS[-1]):
        raise ValueError("Displayed gap exceeds 60 minutes")
    bands = np.searchsorted(GAP_BOUNDS[:-1], gap, side="right").astype(np.uint8)
    direction = np.where(change == 0, 0, np.where(change < 0, 1, 2)).astype(np.uint8)
    under_minute = ((gap > 0) & (gap < 60)).astype(np.uint8)
    records = np.zeros(state.shape, dtype=RECORD)
    records["state"] = state
    records["flags"][valid] = bands | (direction << 2) | (under_minute << 4)
    records["a_seconds"][valid], records["b_seconds"][valid] = np.ceil(a), np.ceil(b)
    records["a_depth_m"][valid], records["b_depth_m"][valid] = ad, bd
    return records


def open_spread(a: Sample, b: Sample) -> FloatArray:
    """Take a difference only where both fields support an open-water comparison."""
    valid = (a.state == VALID) & (b.state == VALID)
    gap = np.full(a.seconds.shape, np.inf)
    gap[valid] = np.abs(b.seconds[valid] - a.seconds[valid])
    return gap


def screen(
    a: Sample, b: Sample, gebco: Sample, outside: Mask, *, native: Sample | None = None
) -> tuple[States, Row]:
    """Apply the fixed display support and count alternate cutoffs without displaying them."""
    # D-034 always uses native ETOPO2, even when the selected A grid is coarser.
    baseline = a if native is None else native
    legacy = open_spread(baseline, gebco) <= GAP_BOUNDS[-1]
    gap = open_spread(a, b)
    horizon = (a.seconds <= HORIZON_SECONDS) & (b.seconds <= HORIZON_SECONDS)
    states = np.full(a.state.shape, VALID, dtype=np.uint8)
    states[~legacy | (gap > GAP_BOUNDS[-1])] = SPREAD
    states[~horizon] = HORIZON
    for code in (DISCONNECTED, COAST, NO_DATA, OUTSIDE, LAND):
        excluded = (a.state == code) | (b.state == code) | (gebco.state == code)
        states[excluded | (baseline.state == code)] = code
    states[outside] = OUTSIDE
    if not np.array_equal(states == VALID, ~outside & horizon & legacy & (gap <= GAP_BOUNDS[-1])):
        raise ValueError("State histogram does not reconcile to paired eligibility")

    stats: Row = {"display_total": states.size, "selected_open_finite": int(np.isfinite(gap).sum())}
    for minutes in (30, 60, 120):
        within = (gap <= minutes * 60) & ~outside
        for name, mask in (
            ("pre_horizon", within),
            ("pre_d034", within & horizon),
            ("post_d034", within & horizon & legacy),
        ):
            stats[f"shown_{minutes}m_{name}"] = int(mask.sum())
    for label, code in STATE_CODES.items():
        stats[f"display_{label}"] = int(np.count_nonzero(states == code))
    return states, stats


def sample_display(
    grid: BathymetryGrid,
    field: FloatArray,
    source_states: States,
    lon: FloatArray,
    lat: FloatArray,
) -> Sample:
    """Sample containing display cells without assuming a probe registration."""
    wet = source_states == WET
    valid = np.isfinite(lon) & np.isfinite(lat)
    row, col = containing_pixels(grid, lon[valid], lat[valid])
    codes = source_states[row, col]
    time = field[row, col]
    state = np.full(lon.shape, OUTSIDE, dtype=np.uint8)
    state[valid] = np.select(
        [
            codes == DRY,
            codes == MISSING,
            (codes == MIXED) | coastal_pixels(wet, row, col),
            ~np.isfinite(time),
        ],
        [LAND, NO_DATA, COAST, DISCONNECTED],
        default=VALID,
    )
    elapsed, depth = np.full(lon.shape, np.inf), np.full(lon.shape, np.nan)
    elapsed[valid], depth[valid] = time, -grid.elevation_m[row, col]
    return Sample(elapsed, depth, state)


def sample_grid(
    grid: BathymetryGrid,
    field: FloatArray,
    source_states: States,
    lon: FloatArray,
    lat: FloatArray,
) -> tuple[Sample, FloatArray, Row]:
    """Sample actual containing pixels, periodizing only longitude, plus the UL03 probes."""
    wet = source_states == WET
    missing = source_states == MISSING
    sample = sample_display(grid, field, source_states, lon, lat)
    probe_lon, probe_lat, area = probe_axes()
    probes, totals = probe_product(
        grid.lon, grid.lat, wet, missing, field, probe_lon, probe_lat, area
    )
    yr, xc = containing_pixels(
        grid, np.tile(probe_lon, len(probe_lat)), np.repeat(probe_lat, len(probe_lon))
    )
    mixed = source_states[yr, xc] == MIXED
    totals["mixed_count"], totals["mixed_area_km2"] = int(mixed.sum()), float(area[mixed].sum())
    totals["dry_count"] = int(totals["dry_count"] or 0) - int(mixed.sum())
    totals["dry_area_km2"] = float(totals["dry_area_km2"] or 0) - float(area[mixed].sum())
    return sample, probes, totals


def check_source(
    grid: BathymetryGrid,
    event: dict[str, str],
    receipt: dict[str, str],
    indices: tuple[int, int],
) -> None:
    """Match containing source pixel, relief, and geodesic offset to the receipt."""
    x, y = float(event["longitude"]), float(event["latitude"])
    row, col = source_cell(grid, x, y)
    lon, lat = float(grid.lon[col]), float(grid.lat[row])
    if (
        (row, col) != indices
        or lon != float(receipt["cell_lon"])
        or lat != float(receipt["cell_lat"])
        or float(grid.elevation_m[row, col]) != float(receipt["elevation_m"])
        or not isclose(
            float(haversine_m(x, y, lon, lat)),
            float(receipt["offset_m"]),
            rel_tol=1e-12,
            abs_tol=1e-8,
        )
    ):
        raise ValueError("Source registration does not match receipt")


def load_scale(
    scale: Path,
    native: BathymetryGrid,
    event: dict[str, str],
    native_receipt: dict[str, str],
) -> tuple[BathymetryGrid, States, Path, dict[str, str]]:
    """Verify UL02 output against its frozen native parent and exact block registration."""
    source_path = scale / "sources.csv"
    if source_path.is_symlink():
        raise ValueError("Unexpected scale source receipt path")
    with source_path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    event_id = event["event_id"]
    path, field = scale / "etopo6.npz", scale / f"{event_id}-etopo6.npy"
    nr, nc = (int(event[f"etopo_source_{axis}"]) for axis in ("row", "col"))
    expected = dict(
        event_id=event_id,
        origin_utc=event["origin_utc"],
        status="solved",
        source_state="wet",
        grid_path=path.name,
        seconds_path=field.name,
        solver="fmm",
        periodic_longitude="True",
        connectivity_verified="True",
        field_receipts_sha256=FIELD_RECEIPTS_SHA256,
        native_inventory_sha256=INVENTORY,
        models_sha256=MODELS,
        seconds_dtype="float64",
        earth_radius_m=str(EARTH_RADIUS_M),
        gravity_m_s2=str(GRAVITY_M_S2),
        resolution_arcmin="6",
        native_source_row=str(nr),
        native_source_col=str(nc),
        source_row=str(nr // 3),
        source_col=str(nc // 3),
        **{
            f"native_{key}": native_receipt[key]
            for key in ("grid_sha256", "axes_sha256", "seconds_sha256")
        },
    )
    if (
        len(rows) != 1
        or any(rows[0].get(k) != v for k, v in expected.items())
        or any(float(rows[0][axis]) != float(event[axis]) for axis in ("longitude", "latitude"))
    ):
        raise ValueError("Scale receipt does not match the verified native case")
    receipt = rows[0]
    _require_digest(path, receipt["grid_sha256"])
    grid, state = coarsen(native)
    expected_arrays = dict(lon=grid.lon, lat=grid.lat, elevation_m=grid.elevation_m, state=state)
    with np.load(path, allow_pickle=False) as arrays:
        if set(arrays.files) != expected_arrays.keys() or any(
            arrays[key].dtype != value.dtype
            or not np.array_equal(arrays[key], value, equal_nan=True)
            for key, value in expected_arrays.items()
        ):
            raise ValueError("Scale relief, block states, or axes do not match the verified parent")
    if any(
        int(receipt[f"{name}_cells"]) != int((state == code).sum())
        for code, name in enumerate(STATE_NAMES)
    ):
        raise ValueError("Scale block counts differ from receipt")
    indices = nr // 3, nc // 3
    check_source(grid, event, receipt, indices)
    _field_counts(field, state == WET, *indices, receipt)
    return grid, state, field, receipt


def build(
    grid_root: Path, fields: Path, scale: Path, out: Path, event_id: str = PILOT_EVENT
) -> None:
    """Read only, reconcile the display masks, and write two reviewable payloads once."""
    local = out.resolve()
    if (
        out.exists()
        or out.is_symlink()
        or not local.is_relative_to(LOCAL_ROOT)
        or local == LOCAL_ROOT
    ):
        raise ValueError("Output must be a new directory beneath data/interim/scale-v1")
    parent = next(p for p in local.parents if p.is_dir())
    if disk_usage(parent).free < 2 * WIDTH * HEIGHT * RECORD.itemsize + 1_000_000:
        raise ValueError("Insufficient free space for both local payloads")

    events = cohort()
    if event_id not in events:
        raise ValueError(f"Event is not in the frozen grid cohort: {event_id}")
    event = events[event_id]
    receipts = _receipts(events)
    lon, lat = pixel_centres()
    outside = ~(np.isfinite(lon) & np.isfinite(lat))
    samples: dict[str, Sample] = {}
    probes: dict[str, FloatArray] = {}
    totals: dict[str, Row] = {}
    manifest: dict[str, dict[str, str | int]] = {}
    for key, name, arcmin, _, pin in PRODUCTS:
        receipt = receipts[event_id, key]
        if receipt["grid_sha256"] != pin:
            raise ValueError(f"Relief receipt does not match pinned product: {key}")
        grid = load_etopo(grid_root) if key == "etopo" else load_bathymetry(grid_root, arcmin)
        missing = np.isnan(grid.elevation_m)
        wet = np.isfinite(grid.elevation_m) & (grid.elevation_m < 0)
        axes, field = fields / f"{key}.npz", fields / f"{event_id}-{key}.npy"
        _require_digest(axes, receipt["axes_sha256"])
        _validate_axes(axes, grid, wet, missing)
        row, col = int(event[f"{key}_source_row"]), int(event[f"{key}_source_col"])
        check_source(grid, event, receipt, (row, col))
        _field_counts(field, wet, row, col, receipt)
        source_states = np.full(wet.shape, DRY, dtype=np.uint8)
        source_states[wet], source_states[missing] = WET, MISSING
        samples[key], probes[key], totals[key] = sample_grid(
            grid,
            np.load(field, allow_pickle=False, mmap_mode="r"),
            source_states,
            lon,
            lat,
        )
        manifest[key] = dict(
            name=name,
            resolution_arcmin=arcmin,
            **{k: receipt[k] for k in ("grid_sha256", "axes_sha256", "seconds_sha256")},
        )
        del wet, missing, source_states
        if key == "etopo":
            coarse, scale_states, scale_field, derived = load_scale(scale, grid, event, receipt)
            samples["etopo6"], probes["etopo6"], totals["etopo6"] = sample_grid(
                coarse,
                np.load(scale_field, allow_pickle=False, mmap_mode="r"),
                scale_states,
                lon,
                lat,
            )
            manifest["etopo6"] = dict(
                name="ETOPO2v2c area-weighted 3×3 wet blocks",
                resolution_arcmin=6,
                grid_sha256=derived["grid_sha256"],
                seconds_sha256=derived["seconds_sha256"],
                source_receipt_sha256=digest(scale / "sources.csv"),
            )
        del grid

    a, gebco = samples["etopo"], samples["gebco"]
    coast = (a.state == COAST) | (gebco.state == COAST)
    _, legacy = encode_playback(gebco.seconds[~outside], a.seconds[~outside], coast[~outside])
    legacy["projected"] = int((~outside).sum())
    _require_digest(PLAYBACK, PLAYBACK_SHA256)
    with PLAYBACK.open(encoding="utf-8", newline="") as file:
        reference = next(row for row in csv.DictReader(file) if row["event_id"] == event_id)
    if (
        any(value != int(reference[key]) for key, value in legacy.items())
        or np.count_nonzero(open_spread(a, gebco) <= GAP_BOUNDS[-1]) != legacy["shown_60m"]
    ):
        raise ValueError("D-034 mask does not match pinned playback eligibility")

    pairs: dict[str, dict[str, object]] = {}
    coverage: list[Row] = []
    payloads: dict[str, tuple[str, bytes]] = {}
    for pair, key in (("product", "gebco"), ("scale", "etopo6")):
        b = samples[key]
        state, stats = screen(a, b, gebco, outside)
        records = encode(a.seconds, b.seconds, a.depth, b.depth, state)
        payload = records.tobytes(order="C")
        path = f"{event_id}.{pair}.bin"
        payloads[pair] = path, payload
        cov: Row = dict(event_id=event_id, pair=pair)
        cov.update(stats)
        for side, grid_key in (("a", "etopo"), ("b", key)):
            cov.update({f"{side}_{k}": v for k, v in totals[grid_key].items()})
        cov.update(summarize(probes["etopo"], probes[key], probe_axes()[2]))
        coverage.append(cov)
        pairs[pair] = dict(
            file=path,
            byte_length=len(payload),
            a_field=manifest["etopo"],
            b_field=manifest[key],
            state_counts={name: stats[f"display_{name}"] for name in STATE_CODES},
        )

    # The directory and each file are exclusive; reviewed experiments are never overwritten.
    out.mkdir(parents=True)
    for pair, (filename, payload) in payloads.items():
        path = out / filename
        with path.open("xb") as file:
            file.write(payload)
        pairs[pair]["sha256"] = digest(path)
    write_table(out / "coverage.csv", coverage)
    index = dict(
        schema_version=1,
        cohort=sorted(events),
        width=WIDTH,
        height=HEIGHT,
        event=dict(
            id=event_id,
            origin_utc=event["origin_utc"],
            longitude=float(event["longitude"]),
            latitude=float(event["latitude"]),
        ),
        projection=dict(crs=DISPLAY_CRS, pixel_size_m=20000, row_order="north-first; west-to-east"),
        record=dict(
            stride_bytes=RECORD.itemsize,
            byte_order="little-endian",
            state_codes=STATE_CODES,
            layout=[
                "a_seconds:u32",
                "b_seconds:u32",
                "a_depth_m:u16",
                "b_depth_m:u16",
                "state:u8",
                "flags:u8",
            ],
            flags=dict(
                band_bits=[0, 1],
                direction_bits=[2, 3],
                under_minute_bit=4,
                direction_codes=dict(equal=0, earlier=1, later=2),
                band_upper_seconds=GAP_BOUNDS,
            ),
        ),
        d034=dict(receipt_sha256=PLAYBACK_SHA256, **legacy),
        coverage=dict(
            file="coverage.csv",
            sha256=digest(out / "coverage.csv"),
            geographic_probes="1-degree strata; center offset +0.55 deg; spherical km²",
        ),
        limits=dict(
            selected_horizon_seconds=HORIZON_SECONDS, maximum_spread_seconds=GAP_BOUNDS[-1]
        ),
        field_receipts_sha256=FIELD_RECEIPTS_SHA256,
        pairs=pairs,
    )
    with (out / "index.json").open("x", encoding="utf-8", newline="\n") as file:
        file.write(
            json.dumps(index, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        )


def main() -> None:
    """Write a fresh offline run for one frozen event."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", default=PILOT_EVENT)
    parser.add_argument("--grid-root", required=True, type=Path)
    parser.add_argument("--fields", default=FIELDS, type=Path)
    parser.add_argument("--scale", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        build(args.grid_root, args.fields, args.scale, args.out, args.event)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Grid pair export rejected: {exc}\n")
    print(f"Exported offline grid pairs for {args.event}")


if __name__ == "__main__":
    main()
