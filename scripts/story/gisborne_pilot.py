"""Run two local GeoClaw grids for one named Gisborne scenario, not a hindcast."""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib
import json
import os
import subprocess
from contextlib import chdir
from pathlib import Path

import numpy as np

from analysis.story.bathymetry import BathymetryGrid, FloatArray
from analysis.story.historical_relief import ETOPO_SHA256, load_etopo

CLAWPACK_VERSION = "5.14.0"
EVENT_ID = "us10006jbi"
ORIGIN = "2016-09-01T16:37:57.300Z"
SOURCE_URL = "https://doi.org/10.1029/2018JB015832"
SOURCE = {
    "longitude": 179.03,
    "latitude": -37.19,
    "coordinate_specification": "centroid",
    "depth": 27_800.0,
    "length": 45_130.0,
    "width": 21_580.0,
    "slip": 1.30,
    "mu": 40e9,
    "strike": 354.0,
    "dip": 20.0,
    "rake": -134.0,
}
BOUNDS = (172, 186, -43, -31)  # continuous degrees east / north
TOPO_MARGIN = 0.5  # degrees beyond computational domain
PROBES = {
    "west": (177.5, -37.4),
    "east": (181.0, -37.8),
    "south": (180.0, -39.0),
}
RESOLUTION_MINUTES = (4, 2)  # uniform grids, held-fixed 2′ topography and deformation inputs
RAMP_SECONDS = 1.0
DTOPO_QUANTIZATION_M = 0.001
HORIZON_SECONDS = 2700
REPORT_SAMPLE_SECONDS = 60
DRY_TOLERANCE = 0.001


def crop_across_dateline(grid: BathymetryGrid) -> BathymetryGrid:
    """Select a continuous cell-center strip and refuse gaps or missing elevations."""
    west, east, south, north = BOUNDS
    wrapped = grid.lon % 360
    x = np.flatnonzero((wrapped >= west - TOPO_MARGIN) & (wrapped <= east + TOPO_MARGIN))
    x = x[np.argsort(wrapped[x])]
    y = np.flatnonzero((grid.lat >= south - TOPO_MARGIN) & (grid.lat <= north + TOPO_MARGIN))
    lon, lat = wrapped[x], grid.lat[y]
    z = grid.elevation_m[np.ix_(y, x)]
    if (
        len(lon) < 2
        or len(lat) < 2
        or not (lon[0] < west < east < lon[-1] and lat[0] < south < north < lat[-1])
        or not np.allclose(np.diff(lon), 1 / 30, rtol=0, atol=1e-10)
        or not np.allclose(np.diff(lat), 1 / 30, rtol=0, atol=1e-10)
        or not np.isfinite(z).all()
    ):
        raise ValueError("Incomplete, irregular or missing ETOPO coverage in pilot region")
    return BathymetryGrid(lon, lat, z)


def probe_series(path: Path, seconds: FloatArray) -> FloatArray:
    """Read GeoClaw level/time/depth/eta; interpolate only supported wet samples."""
    with path.open(encoding="utf-8") as record:
        values: FloatArray = np.loadtxt(record, dtype=np.float64, ndmin=2)
    if values.shape[1] != 4 or values.shape[0] < 2 or not np.isfinite(values).all():
        raise ValueError(f"Invalid or short GeoClaw probe: {path}")
    level, times, depth, eta = (values[:, k] for k in range(4))
    if np.any(level != 1) or np.any(np.diff(times) <= 0):
        raise ValueError(f"Unexpected level or nonincreasing time: {path}")
    if np.any(depth <= DRY_TOLERANCE):
        raise ValueError(f"Probe contains dry samples: {path}")
    if not np.isfinite(seconds).all() or np.any((seconds < times[0]) | (seconds > times[-1])):
        raise ValueError(f"Requested time outside probe support: {path}")
    if np.any(np.diff(times) > REPORT_SAMPLE_SECONDS):
        raise ValueError(f"Gap larger than the reporting interval: {path}")
    return np.interp(seconds, times, eta)


def build(grid_root: Path, solver: Path, output: Path) -> None:
    """Build shared inputs, run both Fortran simulations, and save local evidence."""
    clawpack = importlib.import_module("clawpack")
    if clawpack.__version__ != CLAWPACK_VERSION:
        raise ValueError(f"Use the pinned Clawpack {CLAWPACK_VERSION} source")
    dtopo_module = importlib.import_module("clawpack.geoclaw.dtopotools")
    topo_module = importlib.import_module("clawpack.geoclaw.topotools")
    clawutil = importlib.import_module("clawpack.clawutil.data")
    solver = solver.resolve(strict=True)
    output = output.resolve()
    output.mkdir(parents=True)
    grid = crop_across_dateline(load_etopo(grid_root))
    topo_file, dtopo_file = output / "bathymetry.tt3", output / "okada.tt3"
    topo = topo_module.Topography()
    topo.x, topo.y, topo.Z = grid.lon, grid.lat, grid.elevation_m
    topo.write(str(topo_file), topo_type=3, grid_registration="lower")
    subfault = dtopo_module.SubFault()
    for key, value in SOURCE.items():
        setattr(subfault, key, value)
    fault = dtopo_module.Fault()
    fault.subfaults = [subfault]
    fault.create_dtopography(grid.lon, grid.lat, times=[0.0, RAMP_SECONDS])
    deformation: FloatArray = fault.dtopo.dZ[-1]
    if not np.isfinite(deformation).all() or deformation.min() >= 0 or deformation.max() <= 0:
        raise ValueError("Expected finite, nonzero uplift and subsidence")
    fault.dtopo.write(str(dtopo_file), dtopo_type=3, dZ_format="%.3f")
    dtopo_readback = dtopo_module.DTopography(str(dtopo_file), dtopo_type=3)
    solver_deformation: FloatArray = dtopo_readback.dZ[-1]
    if (
        solver_deformation.shape != deformation.shape
        or not np.array_equal(dtopo_readback.times, [0.0, RAMP_SECONDS])
        or np.any(dtopo_readback.dZ[0] != 0)
        or not np.allclose(
            solver_deformation, deformation, rtol=0, atol=DTOPO_QUANTIZATION_M / 2 + 1e-12
        )
    ):
        raise ValueError("Unexpected GeoClaw deformation after TT3 serialization")

    seconds = np.arange(0, HORIZON_SECONDS, REPORT_SAMPLE_SECONDS, dtype=float)
    series: dict[tuple[int, str], FloatArray] = {}
    first_probe_elapsed_s: dict[int, list[float]] = {}
    west, east, south, north = BOUNDS
    for minutes in RESOLUTION_MINUTES:
        run = output / f"grid-{minutes}min"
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
        model.cfl_desired, model.cfl_max, model.dt_initial = 0.75, 1.0, 0.2
        data.amrdata.amr_levels_max = 1
        data.amrdata.aux_type = ["center", "capacity", "yleft"]
        geo = data.geo_data
        geo.coordinate_system, geo.gravity, geo.earth_radius = 2, 9.81, 6367500.0
        geo.sea_level, geo.dry_tolerance, geo.coriolis_forcing = 0.0, DRY_TOLERANCE, False
        geo.friction_forcing, geo.manning_coefficient, geo.friction_depth = True, [0.025], 1e6
        data.topo_data.topofiles = [[3, str(topo_file)]]
        data.dtopo_data.dtopofiles = [[3, str(dtopo_file)]]
        data.dtopo_data.dt_max_dtopo = 0.2
        data.gaugedata.gauges = [
            [k, x, y, 0.0, float(HORIZON_SECONDS)]
            for k, (x, y) in enumerate(PROBES.values(), 1)
        ]
        data.gaugedata.q_out_fields = {k: [0] for k in range(1, len(PROBES) + 1)}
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
                timeout=240,
                check=True,
            )
        frames = sorted(run.glob("fort.t????"))
        if len(frames) != 1:
            raise ValueError(f"Expected exactly one solver frame: {run}")
        with frames[0].open(encoding="ascii") as frame:
            if float(frame.readline().split()[0]) != HORIZON_SECONDS:
                raise ValueError(f"Solver did not reach the final time: {run}")
        for k, name in enumerate(PROBES, 1):
            series[minutes, name] = probe_series(run / f"gauge{k:05d}.txt", seconds)
        with (run / "gauge00001.txt").open(encoding="utf-8") as west_probe:
            first_times: FloatArray = np.loadtxt(
                west_probe, dtype=np.float64, usecols=1, max_rows=3
            )
        first_probe_elapsed_s[minutes] = first_times.tolist()

    with (output / "gisborne-probes.csv").open("x", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(
            ("grid_arcmin", "probe", "longitude_deg_e", "latitude_deg_n", "elapsed_s", "eta_m")
        )
        for (minutes, name), eta in series.items():
            for time, height in zip(seconds, eta, strict=True):
                writer.writerow((minutes, name, *PROBES[name], int(time), f"{height:.8f}"))
    with (output / "gisborne-run.json").open("x", encoding="utf-8") as handle:
        json.dump(
            {
                "event_id": EVENT_ID, "origin_utc": ORIGIN, "source_url": SOURCE_URL,
                "source_scenario": "Kubota 2018 Table 1 GCMT uniform-slip forward rectangle",
                "source_si": SOURCE,
                "okada_extrema_before_serialization_m": [deformation.min(), deformation.max()],
                "dtopo_tt3_extrema_m": [solver_deformation.min(), solver_deformation.max()],
                "dtopo_tt3_quantization_m": DTOPO_QUANTIZATION_M,
                "bathymetry_sha256": ETOPO_SHA256, "clawpack_version": CLAWPACK_VERSION,
                "topo_tt3_sha256": hashlib.sha256(topo_file.read_bytes()).hexdigest(),
                "dtopo_tt3_sha256": hashlib.sha256(dtopo_file.read_bytes()).hexdigest(),
                "bounds_deg_e_n": BOUNDS, "ramp_s": RAMP_SECONDS, "horizon_s": HORIZON_SECONDS,
                "west_probe_first_native_elapsed_s_by_grid_arcmin": first_probe_elapsed_s,
                "solver_sha256": hashlib.sha256(solver.read_bytes()).hexdigest(),
                "grid_arcmin": RESOLUTION_MINUTES, "report_spacing_s": REPORT_SAMPLE_SECONDS,
                "probes_are_observed_gauges": False,
            },
            handle, indent=2, allow_nan=False,
        )
        handle.write("\n")


def main() -> None:
    """Run as a local-only, separately provisioned solver experiment."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grid-root", type=Path, required=True)
    parser.add_argument("--solver", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.grid_root, args.solver, args.output)


if __name__ == "__main__":
    main()
