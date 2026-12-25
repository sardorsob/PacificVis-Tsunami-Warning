"""Refine the FSP forcing clock alone: 0.5 s vs 2 s over the same 208 s domain."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np

from analysis.story.bathymetry import FloatArray
from scripts.story import atico_wave as wave
from scripts.story.sift_wave import check_pin, compare

PINS = {
    "source.json": "940460c429cb2650521394cc0eb269ae6cc5ab67e5fb0339509de4b84e26474c",
    "half.csv": "049be9da9eed9e41ebd445544a902c50a8efddf00cb92c984dd1e560c66d3fb9",
    "half.json": "e47018427b031232cf8da52ef79acd23d6eef9e80906436687c99ea5fa701548",
    "comparisons.json": "9b8ecca222d94833131b713c655a07719db98dc801a016c55532468a9fc4fee3",
}

OUT = wave.OUT / "refined"
WORK = wave.WORK / "refined"
DT = 0.5
END = 208
COARSE = 2


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def verify_inputs() -> None:
    for name, pin in PINS.items():
        check_pin(wave.OUT / name, pin)
    parent = json.loads((wave.OUT / "source.json").read_bytes())
    coarse = wave.WORK / "okada.tt3"
    if parent["dtopo_dt_s"] != COARSE or digest(coarse) != parent["dtopo_sha256"]:
        raise ValueError("Baseline forcing mismatch")


def forcing(solver: Path) -> None:
    verify_inputs()
    check_pin(solver, wave.SOLVER_SHA256)
    patches = wave.read_source(wave.FSP)
    ref = json.loads((wave.OUT / "source.json").read_bytes())
    grid = wave.crop(wave.load_etopo(Path.cwd()), wave.BOUNDS)
    dtopo = wave.okada_module()
    fault = wave.distributed_fault(patches)
    knots = np.arange(0.0, END + DT, DT)
    weights: FloatArray = np.array(
        [
            dtopo.rise_fraction(
                knots,
                patch.rupture_time,
                patch.rise_time,
                patch.rise_time_starting,
                patch.rise_shape,
            )
            for patch in fault.subfaults
        ],
        dtype=float,
    )
    if not np.isfinite(weights).all() or np.any(weights[:, 0]) or np.any(weights[:, -1] != 1):
        raise ValueError("Incomplete activation")
    if shutil.disk_usage(wave.WORK).free < 2 * 1024**3:
        raise OSError("Insufficient scratch space")
    WORK.mkdir(exist_ok=False)
    OUT.mkdir(exist_ok=False)
    target = WORK / "okada.tt3"
    # Accumulate completed patches once. Keep only the Okada arrays still rising.
    complete = np.zeros((len(grid.lat), len(grid.lon)), dtype=float)
    active: dict[int, FloatArray] = {}
    advanced: set[int] = set()
    peak_active = 0
    with (wave.WORK / "okada.tt3").open("rb") as base, target.open("xb") as out:
        header = [base.readline() for _ in range(9)]
        if [float(line.split()[0]) for line in header[:3]] != [len(grid.lon), len(grid.lat), 105]:
            raise ValueError("Different source dimensions")
        if float(header[-1].split()[0]) != COARSE or float(header[5].split()[0]) != 0:
            raise ValueError("Different source clock")
        header[2] = b"%7i       mt \n" % len(knots)
        header[8] = b"%20.14e   dt\n" % DT
        out.writelines(header)
        fmt = b"%.3f " * len(grid.lon) + b"\n"
        for index, t in enumerate(knots):
            rising = np.zeros_like(complete)
            for k in np.flatnonzero(weights[:, index] > 0).tolist():
                if k in advanced:
                    continue
                if k not in active:
                    patch = fault.subfaults[k]
                    active[k] = patch.okada(grid.lon, grid.lat, set_dtopo=False).dZ[0]
                frac = weights[k, index]
                if frac == 1.0:
                    complete += active.pop(k)
                    advanced.add(k)
                else:
                    rising += frac * active[k]
            peak_active = max(peak_active, len(active))
            frame = complete + rising
            if not np.isfinite(frame).all():
                raise ValueError("Nonfinite motion")
            for line in frame[::-1]:
                packet = fmt % tuple(line)
                if t % COARSE == 0 and packet != base.readline():
                    raise ValueError(f"Shared 2 s knot differs at {t}")
                out.write(packet)
        if active or len(advanced) != len(patches) or base.read():
            raise ValueError("Incomplete fault or baseline")
    ref.update(
        dtopo_dt_s=DT,
        dtopo_sha256=digest(target),
        max_active_fields=peak_active,
        knots=len(knots),
        shared_frames_byte_identical=105,
        reference_sha256=PINS["source.json"],
    )
    with (OUT / "source.json").open("x", encoding="utf-8") as handle:
        json.dump(ref, handle, indent=2, allow_nan=False)
        handle.write("\n")


def sampled_duration(trace: FloatArray, threshold: float) -> dict[str, int | None | bool]:
    """Discrete support, including disjoint intervals; never infer between samples."""
    if trace.ndim != 1 or not trace.size or not np.isfinite(trace).all() or threshold <= 0:
        raise ValueError("Invalid threshold series")
    mask = np.abs(trace) >= threshold
    ticks = np.flatnonzero(mask)
    return dict(
        first_s=int(ticks[0]) * wave.REPORT_SAMPLE_SECONDS if ticks.size else None,
        last_s=int(ticks[-1]) * wave.REPORT_SAMPLE_SECONDS if ticks.size else None,
        count=int(ticks.size),
        exceeds_at_last_sample=bool(mask[-1]),
        left_sampled_support_s=int(mask[:-1].sum()) * wave.REPORT_SAMPLE_SECONDS,
    )


def pair_report(a: FloatArray, b: FloatArray) -> dict[str, object]:
    check = compare(a, b)
    return dict(
        screen=check,
        peak_sample_s=[int(np.argmax(abs(x))) * wave.REPORT_SAMPLE_SECONDS for x in (a, b)],
        peak_abs_gap_m=float(np.abs(a).max() - np.abs(b).max()),
        max_trace_gap_m=float(np.max(np.abs(a - b))),
        duration=[
            dict(
                threshold_m=value,
                refined=sampled_duration(a, value),
                baseline=sampled_duration(b, value),
            )
            for value in wave.THRESHOLDS
        ],
    )


def summarize() -> None:
    for name, pin in PINS.items():
        check_pin(wave.OUT / name, pin)
    metadata = json.loads((OUT / "source.json").read_bytes())
    baseline = json.loads((wave.OUT / "half.json").read_bytes())
    current = json.loads((OUT / "half.json").read_bytes())
    for key in (
        "arcmin",
        "target_cfl",
        "ramp_max_step_s",
        "solver_sha256",
        "source_sha256",
        "topo_sha256",
        "input_sha256",
        "horizon_s",
        "bounds_deg_e_n",
        "mode",
    ):
        if current[key] != baseline[key]:
            raise ValueError(f"Different model setting {key}")
    if (
        current["dtopo_sha256"] != metadata["dtopo_sha256"]
        or metadata["reference_sha256"] != PINS["source.json"]
        or metadata["shared_frames_byte_identical"] != 105
        or metadata["knots"] != 417
        or metadata["dtopo_dt_s"] != DT
        or current["arcmin"] != 2
        or min(current["depth_min_m"]) < 100
    ):
        raise ValueError("Refined forcing or probe mismatch")
    a, b = wave.traces(OUT / "half.csv"), wave.traces(wave.OUT / "half.csv")
    result = dict(
        parent_sha256=PINS,
        refined_trace_sha256=digest(OUT / "half.csv"),
        order="0.5 s knots vs existing 2 s knots. All comparisons against half-CFL ETOPO 2′.",
        source_duration_s=END,
        latest_completion_s=metadata["latest_completion_s"],
        minimum_rise_s=metadata["rise_range_s"][0],
        steps_per_shortest_rise=[metadata["rise_range_s"][0] / dt for dt in (DT, COARSE)],
        model_duration_s=wave.HORIZON_SECONDS,
        last_sample_s=wave.HORIZON_SECONDS - wave.REPORT_SAMPLE_SECONDS,
        sampling="Linear interpolation of continuously wet samples at 60 s; eight decimals in m.",
        duration="Sum of 60 s intervals with left |eta| >= threshold. Last sample has no interval.",
        clock="FSP elapsed zero. Offshore sample exceedances are diagnostic only.",
        peak="First absolute peak on sample grid; signed difference of absolute maxima in m.",
        controls="Target CFL 0.375; first step 0.1 s; moving-topography step cap 0.4 s.",
        tolerance="Both 1 cm and 5 cm crossings required; gap <=60 s, normalized max gap <=0.2.",
        limitations="Quadratic rise and original rupture-time ambiguity remain. No validation.",
        reports={site: pair_report(a[site], b[site]) for site in wave.SITES},
    )
    with (OUT / "comparisons.json").open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
        handle.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("source", "run", "compare"))
    parser.add_argument("--solver", type=Path)
    args = parser.parse_args()
    if args.phase == "compare":
        summarize()
    elif not args.solver:
        parser.error("--solver required")
    elif args.phase == "source":
        forcing(args.solver)
    else:
        verify_inputs()
        wave.diagnostic("half", args.solver, refined=True)
