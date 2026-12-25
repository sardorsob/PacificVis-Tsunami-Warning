"""Audit bounded NOAA ComMIT unit responses. Never treat packed bytes as wave heights."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import struct
from importlib import import_module
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data/raw/sift-pilot-v1"
OUT = ROOT / "artifacts/eda/story/sift-pilot-v1"
BASE = "https://sift.pmel.noaa.gov/ComMIT/compressed/"
# Probe centers in degrees east/north, distinct from fault locations.
CENTERS = {
    "cs_073_z": (290, -21.3),
    "cs_027_a": (274.5, 10.2),
    "cs_028_a": (275, 9.9),
    "cs_028_z": (275.1, 10.2),
    "ac_050_a": (228.4, 53.25),
    "ac_051_a": (229.2, 52.63),
}
TRACE = tuple[int, bytes]
POINT = tuple[float, float]


def requests() -> dict[str, str]:
    paths = {"info_sz.dat": BASE + "info_sz.dat"}
    for stem, (x, y) in CENTERS.items():
        for w in (1, 2, 3):
            paths[f"{stem}-{w}.nc"] = (
                f"{BASE}{stem}_ha.nc?xmin={x - w:.3f}&ymin={y - w:.3f}"
                f"&xmax={min(x + w, 291.4):.3f}&ymax={y + w:.3f}"
            )
    return paths


def unpack(data: bytes, limit: int) -> np.ndarray[Any, np.dtype[np.int64]]:
    """Trial SIFT_1.1 residual decoder. Only reconstruct the stored interval."""
    if not data or not 0 < limit <= 1801:
        raise ValueError("Empty or oversized interval")
    out = np.empty(limit, dtype=np.int64)
    offset = count = 0
    while offset < len(data):
        if offset + 3 > len(data):
            raise ValueError("Incomplete segment")
        n, width = struct.unpack_from("<HB", data, offset)
        offset += 3
        if not n or count + n > limit or width not in (0, 1, 2, 4):
            raise ValueError("Invalid count or byte width")
        size = n * width if width else (n + 1) // 2
        if offset + size > len(data):
            raise ValueError("Truncated segment")
        target = out[count : count + n]
        if width:
            target[:] = np.frombuffer(data, dtype=f"<i{width}", count=n, offset=offset)
        else:
            pair = np.frombuffer(data, dtype=np.int8, count=size, offset=offset)
            if n % 2 and pair[-1] & 15 != 8:
                raise ValueError("Unexpected padding nibble")
            target[::2] = pair >> 4
            target[1::2] = (pair[: n // 2] & 15) - 8
        offset += size
        count += n
    return out[:count].cumsum().cumsum()


def audit(
    blob: bytes, stem: str, geometry: list[float]
) -> tuple[dict[str, Any], dict[POINT, TRACE], dict[POINT, tuple[float, float]]]:
    with import_module("scipy.io").netcdf_file(io.BytesIO(blob), mmap=False) as f:
        zone, row, column = stem.split("_")
        code = f"{zone}{int(row)}{column}"
        v = f.variables
        attrs = (
            "Source_Longitude",
            "Source_Latitude",
            "Slip",
            "Strike",
            "Dip",
            "Depth",
            "Source_Length",
            "Source_Width",
            "Rake",
        )
        actual = [float(getattr(f, k)) for k in attrs]
        if (
            f.Conventions != b"SIFT_1.1"
            or f.Source_Code_Name.decode() != code
            or f.Source_Code.decode() != code + "1"
            or not np.allclose(geometry, actual, rtol=0, atol=0.00003)
            or f.Source_Row != int(row)
            or f.Source_Column.decode() != column
            or f.Source_Zone_Code.decode() != zone
        ):
            raise ValueError(f"Unexpected source {stem}: {actual} vs {geometry}")
        if (
            v["ha"].units != b"cm"
            or v["ha"][:].dtype != np.int8
            or v["deformation"].units != b"meters"
            or v["bathymetry"].units != b"meters"
            or not np.isclose(f.Quantization, 0.001)
            or f.Minimum_Offshore_Depth != 20
            or f.Time_Step * f.Steps_Between_Saves != 60
            or not np.array_equal(v["time"][:], np.arange(1801 if zone == "cs" else 1441) * 60)
        ):
            raise ValueError("Unknown units, clock or precision")
        for key in ("lat", "lon", "grid_lat", "grid_lon"):
            if not np.all(np.diff(v[key][:]) > 0):
                raise ValueError("Unordered axis")
        for key in ("deformation", "bathymetry"):
            if (
                v[key].dimensions != ("grid_lat", "grid_lon")
                or np.any(v[key][:] == v[key]._FillValue)
                or not np.isfinite(v[key][:]).all()
            ):
                raise ValueError("Unexpected grid or missing relief")
        x, y = v["grid_lon"][:], v["grid_lat"][:]
        z, h = v["deformation"][:], v["bathymetry"][:]
        grid = {
            (float(a), float(b)): (float(z[i, j]), float(h[i, j]))
            for i, b in enumerate(y)
            for j, a in enumerate(x)
        }
        traces: dict[POINT, TRACE] = {}
        start, end, first = (v[k][:] for k in ("start", "end", "start_time"))
        if any(
            v[k].dimensions != ("lat", "lon") or v[k]._FillValue != -1
            for k in ("start", "end", "start_time")
        ):
            raise ValueError("Unexpected index layout")
        buf = v["ha"][:].tobytes()
        cursor = 0
        short_nonzero = 0
        peak = 0
        errors: list[float] = []
        tails: list[int] = []
        for (i, j), idx in np.ndenumerate(start):
            lo, hi, at = int(idx), int(end[i, j]), int(first[i, j])
            if (lo, hi, at) == (-1, -1, -1):
                continue
            if lo != cursor or not lo <= hi < len(buf) or at < 0:
                raise ValueError("Noncontiguous or invalid indices")
            cursor = hi + 1
            a, b = float(v["lon"][j]), float(v["lat"][i])
            payload = buf[lo:cursor]
            traces[a, b] = (at, payload)
            limit = len(v["time"][:]) - at
            series = unpack(payload, limit)
            tails.append(limit - len(series))
            peak = max(peak, int(abs(series).max()))
            short_nonzero += int(tails[-1] > 0 and series[-1] != 0)
            # Extraction can include a halo beyond the supplied deformation axes.
            ix, iy = int(np.argmin(abs(x - a))), int(np.argmin(abs(y - b)))
            if abs(float(x[ix]) - a) > 0.0002 or abs(float(y[iy]) - b) > 0.0002 or at != 0:
                continue
            errors.append(abs(float(series[0]) * 0.001 + float(z[iy, ix]) * 100))
        if cursor != len(buf) or not errors or max(errors) > 0.000501:
            raise ValueError(
                f"Unconsumed bytes or initial mismatch: {stem} {max(errors, default=-1)}"
            )
        edge = np.concatenate([z[0], z[-1], z[:, 0], z[:, -1]])
        wet = h >= 20
        return (
            dict(
                unit=code,
                history=f.history.decode().splitlines()[0],
                version=f.MOST_Propagation_Version.decode(),
                grid=f.Grid_Filename.decode(),
                axes=f.Grid_Axes_Version.decode(),
                source=dict(zip(attrs, actual, strict=True)),
                time_units=v["time"].units.decode(),
                samples=len(v["time"][:]),
                first_saved_step=int(f.Start_Saving_At_Step),
                step_s=float(f.Time_Step),
                traces=len(traces),
                missing=int((start == -1).sum()),
                payload_bytes=cursor,
                initial_checked=len(errors),
                max_initial_mismatch_cm=max(errors),
                peak_stored_abs_cm=peak * 0.001,
                short_records=sum(t > 0 for t in tails),
                short_nonzero=short_nonzero,
                max_unstored_tail_samples=max(tails),
                max_start_index=int(first.max()),
                native_nodes=len(grid),
                depth_ge_20m=int(wet.sum()),
                deformation_range_m=[float(z.min()), float(z.max())],
                max_abs_edge_m=float(abs(edge).max()),
                wet_peak_abs_deformation_m=float(abs(z[wet]).max()),
                bounds=[float(x[0]), float(x[-1]), float(y[0]), float(y[-1])],
            ),
            traces,
            grid,
        )


# Event-page coefficients applied only to hypothetical synchronous unit responses.
WEIGHTS = {
    "tocopilla": {"cs_073_z": 1.65},
    "hojancha": {"cs_027_a": 0.35, "cs_028_a": 0.40, "cs_028_z": 2.97},
    "haida": {"ac_050_a": 2.8, "ac_051_a": 4.41},
}


def window(traces: dict[str, dict[POINT, TRACE]], weights: dict[str, float]) -> dict[str, Any]:
    """Test only positions with complete records for model indices 0 through 25."""
    common = set(traces[next(iter(weights))])
    for k in weights:
        common.intersection_update(traces[k])
    series: list[list[float]] = []
    for point in sorted(common):
        combined = np.zeros(26)
        for key, weight in weights.items():
            at, buf = traces[key][point]
            samples = unpack(buf, 1801)
            if at != 0 or len(samples) < 26:
                break
            combined += weight * 0.001 * samples[:26]
        else:
            series.append(combined.tolist())
    if not series:
        raise ValueError("No complete common records")
    heights = np.abs(np.asarray(series))
    out: dict[str, Any] = dict(
        common=len(common),
        complete=len(series),
        first_index=0,
        last_index=25,
        weights=weights,
        thresholds_cm={},
    )
    for threshold in (1, 5):
        reached = heights >= threshold
        out["thresholds_cm"][str(threshold)] = dict(
            initially=int(reached[:, 0].sum()),
            later=int((~reached[:, 0] & reached[:, 1:].any(axis=1)).sum()),
            below=int((~reached.any(axis=1)).sum()),
        )
    return out


def run() -> dict[str, Any]:
    manifest = json.loads((OUT / "inputs.json").read_text())
    inputs = manifest["files"]
    if {k: p["url"] for k, p in inputs.items()} != requests():
        raise ValueError("Unexpected source URLs")

    def read(name: str) -> bytes:
        blob = (RAW / name).read_bytes()
        if hashlib.sha256(blob).hexdigest() != inputs[name]["sha256"]:
            raise ValueError(f"Input changed: {name}")
        return blob

    rows = list(csv.reader(read("info_sz.dat").decode().splitlines()[2:], skipinitialspace=True))
    results: dict[str, Any] = {}
    outer: dict[str, dict[POINT, TRACE]] = {}
    for stem in CENTERS:
        (row,) = [r for r in rows if r[1].endswith("/" + stem + "_ha.nc")]
        old: dict[POINT, TRACE] = {}
        grid: dict[POINT, tuple[float, float]] = {}
        for w in (1, 2, 3):
            name = f"{stem}-{w}.nc"
            stats, new, relief = audit(read(name), stem, list(map(float, row[2:])))
            if not old.items() <= new.items() or not grid.items() <= relief.items():
                raise ValueError(f"Nested subsets differ for {name}")
            stats.update(repeated_traces=len(old), repeated_nodes=len(grid), catalog_id=row[0])
            results[name] = stats
            old, grid = new, relief
        outer[stem] = old
    return dict(
        units=results, experimental_windows={k: window(outer, w) for k, w in WEIGHTS.items()}
    )


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, indent=2, allow_nan=False))
