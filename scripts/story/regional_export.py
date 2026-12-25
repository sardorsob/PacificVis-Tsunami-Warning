"""Check single-level GeoClaw patches and export common offshore support, north up."""

import argparse
import csv
import json
from hashlib import sha256
from pathlib import Path
from typing import Any, cast

import numpy as np
from numpy.typing import NDArray
from scipy.ndimage import (  # pyright: ignore[reportMissingTypeStubs]
    label,  # pyright: ignore[reportUnknownVariableType]
)

from analysis.story.bathymetry import FloatArray
from scripts.story.regional_wave import BASE, CASES, IDS, OUT
from scripts.story.sift_wave import SCENARIOS, SOLVER_SHA256

VARIANTS = ("baseline", "product", "time", "product-time", "mesh")


def frame(directory: Path, number: int, bounds: tuple[int, int, int, int]) -> FloatArray:
    """Decode GeoClaw binary64 q=(h,hu,hv,eta), stripping each patch's ghost cells."""
    suffix = f"{number:04d}"
    t = [
        line.split()[0]
        for line in (directory / f"fort.t{suffix}").read_text().splitlines()
        if line.strip()
    ]
    if float(t[0]) != number * 300 or t[1] != "4" or t[4:] != ["2", "2", "binary64"]:
        raise ValueError("Unexpected time or frame layout")
    q = [
        float(line.split()[0])
        for line in (directory / f"fort.q{suffix}").read_text().splitlines()
        if line.strip()
    ]
    if len(q) != 8 * int(t[2]):
        raise ValueError("Patch count")
    raw = np.fromfile(directory / f"fort.b{suffix}", dtype="<f8")
    west, east, south, north = bounds
    dest = np.full(((north - south) * 15, (east - west) * 15, 2), np.nan)
    offset = 0
    for i in range(0, len(q), 8):
        _, level, mx, my, x, y, dx, dy = q[i : i + 8]
        j, k = round((y - south) * 15), round((x - west) * 15)
        w, h = int(mx), int(my)
        if (
            level != 1
            or min(w, h) <= 0
            or w != mx
            or h != my
            or min(j, k) < 0
            or not np.allclose(
                [dx, dy, x, y], [1 / 15, 1 / 15, west + k / 15, south + j / 15], rtol=0, atol=1e-10
            )
        ):
            raise ValueError("Unregistered grid")
        size = (w + 4) * (h + 4) * 4
        patch = raw[offset : offset + size].reshape(h + 4, w + 4, 4)[2:-2, 2:-2, :]
        region = dest[j : j + h, k : k + w]
        if region.shape[:2] != (h, w) or not np.isnan(region).all():
            raise ValueError("Overlapping patches")
        region[:] = patch[:, :, [0, 3]]
        offset += size
    if offset != raw.size or not np.isfinite(dest).all() or dest[:, :, 0].min() < -1e-6:
        raise ValueError("Incomplete or nonphysical frame")
    return dest


def margin(bounds: tuple[int, int, int, int], view: tuple[float, float, float, float]) -> float:
    """Lower bound via great-circle distances to full meridians and bounding parallels."""
    w, e, s, n = bounds
    left, r, b, t = view
    lat = np.deg2rad(max(abs(b), abs(t)))
    delta = np.deg2rad(min(left - w, e - r))
    return float(
        6367.5 * min(np.arcsin(np.cos(lat) * np.sin(delta)), np.deg2rad(min(b - s, n - t)))
    )


def pacific(depth: FloatArray, anchor: tuple[int, int]) -> NDArray[np.bool_]:
    """Four-neighbor water component of offshore probe 1. Regional edges never wrap."""
    labels, _ = cast(tuple[NDArray[np.int32], int], label(depth > 0.001))
    if labels[anchor] == 0:
        raise ValueError("Offshore anchor dry")
    return labels == labels[anchor]


def fields(case: str, variant: str) -> tuple[FloatArray, FloatArray]:
    bounds, (left, r, b, t), duration, _ = CASES[case]
    w, _, s, _ = bounds
    directory = BASE / f"{case}-{variant}" / "grid-4min"
    region = np.s_[(b - s) * 15 : (t - s) * 15, (left - w) * 15 : (r - w) * 15]
    eta: list[FloatArray] = []
    min_depth = np.full(((t - b) * 15, (r - left) * 15), np.inf)
    x, y = SCENARIOS[case][2][0]
    anchor = (int((y - s) * 15), int((x - w) * 15))
    dry = np.ones(min_depth.shape, dtype=bool)
    for i in range(1, duration // 5 + 1):
        values = frame(directory, i, bounds)
        depth = values[:, :, 0]
        min_depth[~pacific(depth, anchor)[region]] = 0.0
        dry &= depth[region] <= 0.001
        # Exclude shoreline neighbors and any cell shallower than 100 m at a snapshot.
        min_depth = np.minimum(
            min_depth,
            np.where(
                np.lib.stride_tricks.sliding_window_view(np.pad(depth, 1, mode="edge"), (3, 3)).min(
                    axis=(-1, -2)
                )
                > 0.001,
                depth,
                0.0,
            )[region],
        )
        eta.append(values[region][:, :, 1].copy())
    min_depth[dry] = -1.0
    return np.stack(eta)[:, ::-1, :], min_depth[::-1, :]


def probes(case: str, variant: str) -> dict[str, FloatArray]:
    with (OUT / f"{case}-{variant}.csv").open() as f:
        rows = list(csv.DictReader(f))
    result: dict[str, FloatArray] = {}
    for name in sorted({r["probe"] for r in rows}):
        items = [r for r in rows if r["probe"] == name]
        if [int(r["elapsed_s"]) for r in items] != list(range(0, CASES[case][2] * 60, 60)):
            raise ValueError("Probe clock")
        result[name] = np.array([float(r["eta_m"]) for r in items])
    return result


def export(case: str, target: Path) -> dict[str, Any]:
    bounds, view, duration, extra = CASES[case]
    meta = {v: json.loads((OUT / f"{case}-{v}.json").read_bytes()) for v in VARIANTS}
    ref = meta["baseline"]
    for variant, m in meta.items():
        if any(
            m[k] != ref[k]
            for k in (
                "case",
                "units_si_deg",
                "dtopo_sha256",
                "catalog",
                "bounds_deg_e_n",
                "horizon_s",
                "solver_sha256",
                "frame_interval_s",
            )
        ) or (
            m["case"] != case
            or m["variant"] != variant
            or m["horizon_s"] != duration * 60
            or m["bounds_deg_e_n"] != list(bounds)
            or m["solver_sha256"] != SOLVER_SHA256
            or m["grid_arcmin"] != ([6] if variant == "mesh" else [4])
            or m["target_cfl"] != (0.375 if variant.endswith("time") else 0.75)
            or (m["topo_sha256"] == ref["topo_sha256"]) != (not variant.startswith("product"))
        ):
            raise ValueError("Scenario mismatch")
    distance = margin(bounds, view)
    reach = max(m["max_initial_depth_linear_wave_distance_km"] for m in meta.values())
    if distance <= reach:
        raise ValueError(f"Boundary exposure {distance} <= {reach}")
    traces = {v: probes(case, v) for v in VARIANTS}
    checks: dict[str, dict[str, float]] = {}
    for name, a in traces["baseline"].items():
        checks[name] = {v: float(np.max(np.abs(a - data[name]))) for v, data in traces.items()}
    snapshots, depths = zip(*(fields(case, v) for v in VARIANTS[:-1]), strict=True)
    good = np.min(depths, axis=0) >= 100
    a, b, at, bt = snapshots
    if not good.any() or not np.isfinite(a[:, good]).all():
        raise ValueError("Empty support")
    gap = b - a
    sensitive = (np.abs(gap) <= np.abs(at - a) + np.abs(bt - b) + 0.0001) | (gap * (bt - at) <= 0)
    # Interleaved float32 metres + status. No numbers exposed for unsupported pixels.
    dtype = np.dtype([("a", "<f4"), ("b", "<f4"), ("flag", "u1")])
    data = np.zeros(a.shape, dtype=dtype)
    data["flag"][:, np.max(depths, axis=0) < 0] = 3
    data["a"][:, good] = a[:, good]
    data["b"][:, good] = b[:, good]
    data["flag"][:, good] = 1 + sensitive[:, good].astype(np.uint8)
    path = target / f"{IDS[case]}.bin"
    payload = data.tobytes()
    with path.open("xb") as stream:
        stream.write(payload)
    return dict(
        id=IDS[case],
        bounds=view,
        minutes=duration,
        interval=5,
        width=good.shape[1],
        height=good.shape[0],
        valid=int(good.sum()),
        cells=good.size,
        bytes=len(payload),
        sha256=sha256(payload).hexdigest(),
        step_caution=int(sensitive[:, good].sum()),
        max_abs_m=[float(np.max(np.abs(z[:, good]))) for z in (a, b, gap)],
        boundary_km=distance,
        speed_screen_km=reach,
        probe_max_abs_gap_from_baseline_m=checks,
        added_probes_east_north=extra,
        release="withheld",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=BASE / "paired")
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    index = {IDS[c]: export(c, args.out) for c in CASES}
    (args.out / "index.json").write_text(json.dumps(index, indent=2, sort_keys=True) + "\n")
