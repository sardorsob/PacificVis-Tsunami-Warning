"""Offline conditional USGS Atico FSP forcing and offshore sensitivity experiment."""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib
import io
import json
import os
import subprocess
import tempfile
from contextlib import chdir
from pathlib import Path
from typing import Any

import numpy as np

from analysis.story.bathymetry import FloatArray
from analysis.story.historical_relief import ETOPO_SHA256, load_etopo
from scripts.story.fine_relief import FINE_PIN, load_fine
from scripts.story.finite_fault_formats import parse_fsp
from scripts.story.gisborne_pilot import CLAWPACK_VERSION, probe_series
from scripts.story.sift_wave import (
    DTOPO_SHA256,
    MAX_GAP_S,
    MAX_RELATIVE_GAP,
    SOLVER_SHA256,
    THRESHOLDS,
    check_pin,
    compare,
    crop,
)

FSP = Path(
    "data/raw/usgs/finite-fault-v1/official20010623203314130_33/1539805157990/complete_inversion.fsp"
)
FSP_PIN = "34fb451642a52be47c58913070a58e902a99873d834f46892b68555086303443"
RECEIPT_PIN = "4e4b7fb8e3c6bdcfe1ec761d186f93764707229201f4d200411da94ce37fa110"
BOUNDS = (278, 292, -25, -11)
SITES = {"p1": (284.5, -18.5), "p2": (285.0, -19.0), "p3": (284.0, -19.0)}
WORK = Path("data/interim/atico-pilot-v1")
OUT = Path("artifacts/eda/story/atico-pilot-v1")
HORIZON_SECONDS = 1500
REPORT_SAMPLE_SECONDS = 60
DRY_TOLERANCE = 0.001
HEADER_MOMENT = 4.8607351e21
STRIKE, DIP = 309.99, 17.53
MODES = {"etopo4": (4, 1.0), "etopo2": (2, 1.0), "gebco2": (2, 1.0), "half": (2, 0.5)}


def read_source(path: Path) -> FloatArray:
    check_pin(path, FSP_PIN)
    data = path.read_bytes()
    parse_fsp(data, 1, -16.26, -73.64, "p000ah4q")
    rows: FloatArray = np.loadtxt(io.BytesIO(data), comments="%", dtype=float)
    validate(rows)
    return rows


def validate(rows: FloatArray) -> None:
    """Validate the independent along-strike and down-dip FSP center increments."""
    if rows.shape != (330, 10) or not np.isfinite(rows).all():
        raise ValueError("Expected all 330 finite centers")
    lat, lon, _, _, z, slip, _, start, rise, moment = rows.T
    if (
        np.any(slip <= 0)
        or np.any(rise <= 0)
        or np.any(start < 0)
        or np.max(start + rise) > 208
        or np.any(moment <= 0)
        or not np.isclose(moment.sum(), HEADER_MOMENT, rtol=0.01)
    ):
        raise ValueError("Unexpected moment, slip or timing")
    if not np.allclose(rows[6 * 22 + 17, [0, 1, 4]], [-16.26, -73.64, 33.0], rtol=0, atol=1e-6):
        raise ValueError("Hypocentral cell mismatch")
    depth = z.reshape(15, 22)
    if not np.allclose(depth, depth[:, :1], rtol=0, atol=1e-6) or not np.allclose(
        np.diff(depth, axis=0), 16 * np.sin(np.deg2rad(DIP)), atol=0.002
    ):
        raise ValueError("Depth spacing differs from fault dip")
    for axis, azimuth, length in (
        (1, STRIKE, 18.0),
        (0, STRIKE + 90, 16 * np.cos(np.deg2rad(DIP))),
    ):
        east = np.diff(lon.reshape(15, 22), axis=axis) * 111.2 * np.cos(np.deg2rad(-16.26))
        north = np.diff(lat.reshape(15, 22), axis=axis) * 111.2
        if not np.allclose(
            east, length * np.sin(np.deg2rad(azimuth)), atol=0.09
        ) or not np.allclose(north, length * np.cos(np.deg2rad(azimuth)), atol=0.09):
            raise ValueError("FSP orientation or spacing mismatch")


def okada_module() -> Any:
    clawpack = importlib.import_module("clawpack")
    if clawpack.__version__ != CLAWPACK_VERSION:
        raise ValueError(f"Use the pinned Clawpack {CLAWPACK_VERSION} source")
    dtopo_module = importlib.import_module("clawpack.geoclaw.dtopotools")
    if not dtopo_module.__file__:
        raise ValueError("Missing GeoClaw source")
    check_pin(Path(dtopo_module.__file__), DTOPO_SHA256)
    return dtopo_module


def distributed_fault(rows: FloatArray) -> Any:
    dtopo_module = okada_module()
    fault = dtopo_module.Fault()
    faults: list[object] = []
    for lat, lon, _, _, z, slip, rake, start, rise, mo in rows:
        patch = dtopo_module.SubFault()
        patch.latitude, patch.longitude, patch.depth = lat, lon % 360, z * 1000.0
        patch.length, patch.width, patch.slip = 18000.0, 16000.0, slip
        patch.strike, patch.dip, patch.rake = STRIKE, DIP, rake
        patch.coordinate_specification = "centroid"
        patch.mu = mo / (patch.length * patch.width * slip)
        patch.rupture_time, patch.rise_time = start, rise
        patch.rise_shape = "quadratic"
        faults.append(patch)
    fault.subfaults = faults
    fault.rupture_type = "kinematic"
    if not np.isclose(fault.Mo(), rows[:, 9].sum(), rtol=1e-10):
        raise ValueError("Moment conversion mismatch")
    return fault


def make_source(solver: Path) -> None:
    """Build one distributed forcing from the local, verified FSP."""
    check_pin(solver, SOLVER_SHA256)
    rows = read_source(FSP)
    receipt = FSP.with_suffix(".fsp.receipt.json")
    check_pin(receipt, RECEIPT_PIN)
    provenance = json.loads(receipt.read_bytes())
    if provenance["sha256"] != FSP_PIN or provenance["publisher_sha256"] != FSP_PIN:
        raise ValueError("Mismatched provenance")
    grid = crop(load_etopo(Path.cwd()), BOUNDS)
    WORK.mkdir(parents=True, exist_ok=False)
    OUT.mkdir(parents=True, exist_ok=True)
    dtopo_file = WORK.resolve() / "okada.tt3"
    dtopo_module = okada_module()
    fault = distributed_fault(rows)
    times = np.arange(0.0, 210.0, 2.0)
    fault.create_dtopography(grid.lon, grid.lat, times=times, slip_tol=0.0)
    dz: FloatArray = fault.dtopo.dZ
    if not np.isfinite(dz).all() or np.any(dz[0]) or dz[-1].min() >= 0 or dz[-1].max() <= 0:
        raise ValueError("Unexpected motion")
    fault.dtopo.write(str(dtopo_file), dtopo_type=3, dZ_format="%.3f")
    back = dtopo_module.DTopography(str(dtopo_file), dtopo_type=3)
    if (
        not np.array_equal(back.times, times)
        or not np.allclose(back.x, grid.lon, rtol=0, atol=1.0e-6)
        or not np.allclose(back.y, grid.lat, rtol=0, atol=1.0e-6)
        or not np.allclose(back.dZ, dz, atol=0.00050001, rtol=0)
    ):
        raise ValueError("Displacement serialization mismatch")
    final: FloatArray = back.dZ[-1]
    edge = np.concatenate([final[[0, -1], :].ravel(), final[:, [0, -1]].ravel()])
    receipt_data = dict(
        fsp=provenance,
        source_sha256=FSP_PIN,
        receipt_sha256=RECEIPT_PIN,
        solver_sha256=SOLVER_SHA256,
        dtopotools_sha256=DTOPO_SHA256,
        clawpack=CLAWPACK_VERSION,
        dtopo_sha256=hashlib.sha256(dtopo_file.read_bytes()).hexdigest(),
        rows=len(rows),
        rejected=0,
        strike=STRIKE,
        dip=DIP,
        length_km=18,
        width_km=16,
        centroid_bounds_lat_lon_depth_km=[
            rows[:, [0, 1, 4]].min(axis=0).tolist(),
            rows[:, [0, 1, 4]].max(axis=0).tolist(),
        ],
        header_moment_nm=HEADER_MOMENT,
        patch_moment_sum_nm=fault.Mo(),
        mw_from_rows=fault.Mw(),
        max_slip_m=rows[:, 5].max(),
        trup_range_s=[rows[:, 7].min(), rows[:, 7].max()],
        rise_range_s=[rows[:, 8].min(), rows[:, 8].max()],
        latest_completion_s=(rows[:, 7] + rows[:, 8]).max(),
        header_cell_1based=150,
        header_cell_trup_s=rows[149, 7],
        first_patch_lat_lon=rows[0, :2].tolist(),
        dtopo_dt_s=2,
        dtopo_final_range_m=[final.min(), final.max()],
        dtopo_edge_max_abs_m=np.abs(edge).max(),
        local_dz_m={
            key: final[np.ix_(np.abs(grid.lat - y) < 0.05, np.abs(grid.lon - x) < 0.05)].tolist()
            for key, (x, y) in SITES.items()
        },
    )
    with (OUT / "source.json").open("x", encoding="utf-8") as handle:
        json.dump(receipt_data, handle, indent=2, allow_nan=False)
        handle.write("\n")


def diagnostic(mode: str, solver: Path, *, refined: bool = False) -> None:
    if refined and mode != "half":
        raise ValueError("Refinement requires the fixed half-CFL reference")
    output = OUT / "refined" if refined else OUT
    scratch = WORK / "refined" if refined else WORK
    check_pin(solver, SOLVER_SHA256)
    check_pin(FSP, FSP_PIN)
    if mode not in MODES:
        raise ValueError("Unapproved sensitivity")
    if any((output / f"{mode}.{ext}").exists() for ext in ("json", "csv")):
        raise FileExistsError("Existing outputs")
    ref = json.loads((output / "source.json").read_bytes())
    dtopo_file = scratch.resolve() / "okada.tt3"
    if refined:
        with dtopo_file.open("rb") as fp:
            if hashlib.file_digest(fp, "sha256").hexdigest() != ref["dtopo_sha256"]:
                raise ValueError("Refined forcing digest mismatch")
    else:
        check_pin(dtopo_file, ref["dtopo_sha256"])
    if (
        ref["source_sha256"] != FSP_PIN
        or ref["solver_sha256"] != SOLVER_SHA256
        or ref["dtopotools_sha256"] != DTOPO_SHA256
        or ref["clawpack"] != CLAWPACK_VERSION
    ):
        raise ValueError("Source evidence mismatch")
    grid = crop(load_etopo(Path.cwd()), BOUNDS)
    if mode == "gebco2":
        other = crop(load_fine(), BOUNDS)
        if not np.array_equal(other.lon, grid.lon) or not np.array_equal(other.lat, grid.lat):
            raise ValueError("Relief registration mismatch")
        grid = other
    with tempfile.TemporaryDirectory(prefix="atico-", dir=scratch) as directory:
        run_root = Path(directory).resolve()
        solver = solver.resolve(strict=True)
        topo_file = run_root / "relief.tt3"
        topo_module = importlib.import_module("clawpack.geoclaw.topotools")
        clawutil = importlib.import_module("clawpack.clawutil.data")
        topo = topo_module.Topography()
        topo.x, topo.y, topo.Z = grid.lon, grid.lat, grid.elevation_m
        topo.write(str(topo_file), topo_type=3, grid_registration="lower")
        seconds = np.arange(0, HORIZON_SECONDS, REPORT_SAMPLE_SECONDS, dtype=float)
        series: dict[str, FloatArray] = {}
        west, east, south, north = BOUNDS
        minutes, factor = MODES[mode]
        run = run_root / f"grid-{minutes}min"
        run.mkdir()
        data = clawutil.ClawRunData("geoclaw", 2)
        model = data.clawdata
        model.lower, model.upper = [west, south], [east, north]
        model.num_cells = [(east - west) * 60 // minutes, (north - south) * 60 // minutes]
        model.num_eqn, model.num_aux, model.capa_index = 3, 3, 2
        model.t0, model.tfinal, model.num_output_times = 0.0, float(HORIZON_SECONDS), 1
        model.output_t0, model.output_format, model.checkpt_style = False, "binary64", 0
        model.output_aux_components = "none"
        model.order, model.transverse_waves, model.use_fwaves = 2, 2, True
        model.num_waves, model.limiter = 3, ["mc"] * 3
        model.source_split = "godunov"
        model.bc_lower, model.bc_upper = ["extrap"] * 2, ["extrap"] * 2
        model.cfl_desired, model.cfl_max, model.dt_initial = 0.75 * factor, 1.0, 0.2 * factor
        data.amrdata.amr_levels_max = 1
        data.amrdata.aux_type = ["center", "capacity", "yleft"]
        geo = data.geo_data
        geo.coordinate_system, geo.gravity, geo.earth_radius = 2, 9.81, 6367500.0
        geo.sea_level, geo.dry_tolerance, geo.coriolis_forcing = 0.0, DRY_TOLERANCE, False
        geo.friction_forcing, geo.manning_coefficient, geo.friction_depth = True, [0.025], 1e6
        data.topo_data.topofiles = [[3, str(topo_file)]]
        data.dtopo_data.dtopofiles = [[3, str(dtopo_file)]]
        data.dtopo_data.dt_max_dtopo = 0.8 * factor
        data.gaugedata.gauges = [
            [k, x, y, 0.0, float(HORIZON_SECONDS)] for k, (x, y) in enumerate(SITES.values(), 1)
        ]
        data.gaugedata.q_out_fields = {k: [0] for k in range(1, len(SITES) + 1)}
        # Clawpack's optional adjoint-data writer imports a cwd-relative logger.
        with chdir(run):
            data.write()
        with (run / "solver.log").open("wb") as log:
            subprocess.run(
                [str(solver)],
                cwd=run,
                env={**os.environ, "OMP_NUM_THREADS": "1"},
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=155,
                check=True,
            )
        frames = sorted(run.glob("fort.t????"))
        if len(frames) != 1:
            raise ValueError(f"Expected exactly one solver frame: {run}")
        with frames[0].open(encoding="ascii") as frame:
            if float(frame.readline().split()[0]) != HORIZON_SECONDS:
                raise ValueError(f"Solver did not reach the final time: {run}")
        for k, name in enumerate(SITES, 1):
            series[name] = probe_series(run / f"gauge{k:05d}.txt", seconds)
        with (run / "gauge00001.txt").open(encoding="utf-8") as gauge:
            times: FloatArray = np.loadtxt(gauge, dtype=np.float64, usecols=1)
        step_range = [float(np.diff(times).min()), float(np.diff(times).max())]
        depths: list[float] = []
        for k in range(1, len(SITES) + 1):
            with (run / f"gauge{k:05d}.txt").open(encoding="utf-8") as gauge:
                depth: FloatArray = np.loadtxt(gauge, dtype=np.float64, usecols=2)
            if depth.min() < 100:
                raise ValueError("Require continuously offshore probes")
            depths.append(float(depth.min()))

        info = dict(
            mode=mode,
            arcmin=minutes,
            target_cfl=0.75 * factor,
            ramp_max_step_s=0.8 * factor,
            topo_sha256=hashlib.sha256(topo_file.read_bytes()).hexdigest(),
            input_sha256=FINE_PIN if mode == "gebco2" else ETOPO_SHA256,
            dtopo_sha256=ref["dtopo_sha256"],
            solver_sha256=SOLVER_SHA256,
            source_sha256=FSP_PIN,
            bounds_deg_e_n=BOUNDS,
            horizon_s=HORIZON_SECONDS,
            depth_min_m=depths,
            native_step_range_s_probe1=step_range,
            native_max_depth_m=float(-grid.elevation_m.min()),
        )
        with (output / f"{mode}.csv").open("x", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(["probe", "lon_e", "lat_n", "elapsed_s", "eta_m"])
            for name, point in SITES.items():
                for t, z in zip(seconds, series[name], strict=True):
                    writer.writerow([name, *point, int(t), f"{z:.8f}"])
        with (output / f"{mode}.json").open("x", encoding="utf-8") as handle:
            json.dump(info, handle, indent=2, allow_nan=False)
            handle.write("\n")
        print(mode, depths, flush=True)


def traces(path: Path) -> dict[str, FloatArray]:
    with path.open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    expected = [
        (name, *point, t)
        for name, point in SITES.items()
        for t in range(0, HORIZON_SECONDS, REPORT_SAMPLE_SECONDS)
    ]
    if [
        (r["probe"], float(r["lon_e"]), float(r["lat_n"]), int(r["elapsed_s"])) for r in rows
    ] != expected:
        raise ValueError("Probe or sample mismatch")
    values = np.array([float(row["eta_m"]) for row in rows], dtype=float)
    if not np.isfinite(values).all() or np.any(values[:: len(expected) // len(SITES)] != 0):
        raise ValueError("Invalid elapsed-zero or nonfinite values")
    return dict(zip(SITES, values.reshape(len(SITES), -1), strict=True))


def summarize() -> None:
    source = json.loads((OUT / "source.json").read_text(encoding="utf-8"))
    read_source(FSP)
    base = json.loads((OUT / "etopo2.json").read_text(encoding="utf-8"))
    reference = traces(OUT / "etopo2.csv")
    results: dict[str, object] = {}
    for mode, (minutes, factor) in MODES.items():
        run = json.loads((OUT / f"{mode}.json").read_text(encoding="utf-8"))
        if (
            run["source_sha256"] != FSP_PIN
            or run["solver_sha256"] != SOLVER_SHA256
            or run["dtopo_sha256"] != source["dtopo_sha256"]
            or run["bounds_deg_e_n"] != list(BOUNDS)
            or run["horizon_s"] != HORIZON_SECONDS
            or run["arcmin"] != minutes
            or run["target_cfl"] != 0.75 * factor
            or run["ramp_max_step_s"] != 0.8 * factor
            or run["mode"] != mode
            or len(run["depth_min_m"]) != len(SITES)
            or min(run["depth_min_m"]) < 100
            or run["input_sha256"] != (FINE_PIN if mode == "gebco2" else ETOPO_SHA256)
            or (run["topo_sha256"] == base["topo_sha256"]) != (mode != "gebco2")
        ):
            raise ValueError("Non-matching source, relief, probes, clock or grid")
        traces_path = OUT / f"{mode}.csv"
        samples = traces(traces_path)
        results[mode] = dict(
            csv_sha256=hashlib.sha256(traces_path.read_bytes()).hexdigest(),
            max_depth_speed_path_km=float(
                np.sqrt(9.81 * run["native_max_depth_m"]) * HORIZON_SECONDS / 1000
            ),
            comparison={k: compare(samples[k], reference[k]) for k in SITES}
            if mode != "etopo2"
            else {},
        )
    summary = dict(
        subject="Independent, conditional Atico 2001 distributed-source sensitivity",
        classification="Caution: uncertain first patch, rise shape and mesh response",
        source="USGS Hayes (NEIC, 2014), FSP created 2017-02-03. Product ID in source.json.",
        datum="FSP horizontal and depth reference unknown. Model sea level zero.",
        terms="unknown",
        rise="FSP cosine law retained in metadata only. Used a symmetric quadratic rise.",
        local_dz_definition="Final moving-bottom samples within 0.05 deg of offshore probe",
        branch="Independent of published contours, archive displacements and historical MOST.",
        reference_mw=8.38,
        hypocentral_centroid_lat_lon_depth_km=[-16.26, -73.64, 33.0],
        spatial_grid="Uniform 2′ and 4′, fixed 2′ dtopography. Extrapolation all sides.",
        geometry="FSP 22×15 centers, lat/lon degrees, centroid depth positive down km to m",
        activation="TRUP/RISE s, slip m, rake degrees; longitude wrapped to 0–360 E.",
        kinematics="Retain all FSP delays. Quadratic rise in place of unspecified cosine split.",
        uncertainty="Vertical Okada, common Poisson assumption; no horizontal-slope correction.",
        rigidity="Match each rounded row moment in N m via mu=Mo/(area*slip); no slip scaling.",
        moment_fraction_over_header=(source["patch_moment_sum_nm"] / HEADER_MOMENT - 1),
        convention="SF_MOMENT treated as N m from header sum agreement; field label lacks unit.",
        clock="Elapsed since FSP time zero only. First row starts 3.4 s before hypocentral cell.",
        limitation="Independent solver, no catalog time reassignment or historical validation.",
        displacement="2′ vertical bottom change, 0–208 s at 2 s, linear between 1 mm TT3 samples",
        timing_limit="Fastest 1.8 s rise underresolved. Half-CFL refines solver only.",
        registration="ETOPO2v2c or GMT GEBCO 2025 2′ center relief integrated on uniform grids",
        equation="GeoClaw nonlinear shallow water, extrapolation, sea level 0 m, no Coriolis",
        friction="Manning 0.025; wet/dry threshold 0.001 m, g=9.81 m/s², R=6367500 m",
        bounds="Open-boundary initial-depth wave-speed screen only; reflection untested.",
        local_warning="Probe-local initial deformation affects 1 cm picks. No arrival inference.",
        event_clock="Unknown correspondence to observation, archive, bulletin or provider clocks",
        csv="Offshore signed eta m, linear interpolation of wet samples at 0..1440 s by 60 s",
        service="Research only. No calibration, historical validation or release.",
        order="Each variant vs ETOPO 2′, target CFL 0.75 on a common 1-minute sample clock",
        controls="4′ mesh, GEBCO 2025 2′, or ETOPO 2′ with target CFL and ramp step halved",
        screen="First |eta| >= threshold; missing crossing means caution. Same as SIFT pilot.",
        normalized_gap="L-infinity difference / max(0.01 m, ETOPO 2′ peak absolute eta)",
        thresholds_m=THRESHOLDS,
        gap_limit_s=MAX_GAP_S,
        relative_limit=MAX_RELATIVE_GAP,
        nearest_probe_boundary_lower_km=6.0 * np.cos(np.deg2rad(25.0)) * np.deg2rad(1.0) * 6367.5,
        runs=results,
    )
    with (OUT / "comparisons.json").open("x", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2, allow_nan=False)
        handle.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("source", *MODES, "compare"))
    parser.add_argument("--solver", type=Path)
    args = parser.parse_args()
    if args.phase == "compare":
        summarize()
    elif args.solver is None:
        parser.error("--solver required")
    elif args.phase == "source":
        make_source(args.solver)
    else:
        diagnostic(args.phase, args.solver)
