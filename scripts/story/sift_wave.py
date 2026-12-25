"""Bounded, independent GeoClaw point diagnostics for candidate SIFT rectangles."""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib
import json
import os
import subprocess
import tempfile
from contextlib import chdir
from pathlib import Path

import numpy as np

from analysis.story.bathymetry import BathymetryGrid, FloatArray
from analysis.story.historical_relief import ETOPO_SHA256, load_etopo
from scripts.story.fine_relief import FINE_PIN, load_fine
from scripts.story.gisborne_pilot import CLAWPACK_VERSION, probe_series

SOLVER_SHA256 = "28163f4169f1617a5169d9f98b0257d297eed67bffb39885e4491e6a19ad98dc"
CATALOG_SHA256 = "b10c3ecf96f2133feb71207f42fdb1b3d35f2683a47d934e5988cd52c656ab4f"
DTOPO_SHA256 = "befbdca07525497d79b60a4d214348db2362567cd79bb15784ee5d2140df49ec"
CATALOG = Path("data/raw/sift-pilot-v1/info_sz.dat")
SCENARIOS = {
    "tocopilla": (
        {"csszz73": 1.65},
        (282, 298, -29, -14),
        [(289.0, -21.3), (288.5, -21.6), (288.0, -21.0)],
    ),
    "hojancha": (
        {"cssza27": 0.35, "cssza28": 0.40, "csszz28": 2.97},
        (266, 283, 2, 18),
        [(274.0, 9.0), (273.5, 9.0), (274.5, 8.5)],
    ),
    "haida": (
        {"acsza50": 2.8, "acsza51": 4.41},
        (217, 237, 45, 61),
        [(227.0, 52.5), (226.5, 52.0), (227.5, 52.0)],
    ),
}
HORIZON_SECONDS = 1500
REPORT_SAMPLE_SECONDS = 60
RESOLUTION_MINUTES = (4, 2)
RAMP_SECONDS = 1.0
DRY_TOLERANCE = 0.001
DTOPO_QUANTIZATION_M = 0.001
THRESHOLDS = (0.01, 0.05)
MAX_GAP_S = 60
MAX_RELATIVE_GAP = 0.20


def check_pin(path: Path, expected: str) -> None:
    if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Unverified input: {path.name}")


def rectangles(path: Path, slips: dict[str, float]) -> list[dict[str, float]]:
    # Match local Clawpack SiftFault units without calling its network loader.
    check_pin(path, CATALOG_SHA256)
    found: dict[str, dict[str, float]] = {}
    with path.open(encoding="ascii") as handle:
        for row in csv.reader(handle, skipinitialspace=True):
            if not row or row[0] not in slips:
                continue
            name = row[0]
            lon, lat, unit, strike, dip, depth, length, width, rake = map(float, row[2:])
            if name in found or unit != 1 or not 0 < slips[name] <= 5:
                raise ValueError("Unexpected slip or duplicate source")
            found[name] = dict(
                longitude=lon,
                latitude=lat,
                strike=strike,
                dip=dip,
                rake=rake,
                depth=depth * 1000,
                length=length * 1000,
                width=width * 1000,
                slip=slips[name],
                mu=4e10,
            )
    if set(found) != set(slips):
        raise ValueError("Missing source")
    return [found[key] for key in slips]


def crop(grid: BathymetryGrid, bounds: tuple[int, int, int, int]) -> BathymetryGrid:
    west, east, south, north = bounds
    wrapped = grid.lon % 360
    x = np.flatnonzero((wrapped >= west - 0.5) & (wrapped <= east + 0.5))
    x = x[np.argsort(wrapped[x])]
    y = np.flatnonzero((grid.lat >= south - 0.5) & (grid.lat <= north + 0.5))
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


def compare(a: FloatArray, b: FloatArray) -> dict[str, object]:
    if a.shape != b.shape or a.ndim != 1 or not a.size or not np.isfinite([a, b]).all():
        raise ValueError("Invalid paired traces")

    def first(x: FloatArray, threshold: float) -> int | None:
        indices = np.flatnonzero(np.abs(x) >= threshold)
        return int(indices[0]) * REPORT_SAMPLE_SECONDS if indices.size else None

    crossings = [[first(a, h), first(b, h)] for h in THRESHOLDS]
    relative = float(np.max(np.abs(a - b)) / max(0.01, float(np.max(np.abs(b)))))
    within = relative <= MAX_RELATIVE_GAP and all(
        x is not None and y is not None and abs(x - y) <= MAX_GAP_S for x, y in crossings
    )
    return dict(
        first_crossings_s=crossings,
        normalized_linf=relative,
        peak_abs_m=[float(np.max(np.abs(x))) for x in (a, b)],
        status="within pilot tolerances" if within else "caution",
    )


def run_case(
    case: str, solver: Path, grid_root: Path, output: Path, variant: str = "resolution"
) -> None:
    if variant not in {"resolution", "product", "time"}:
        raise ValueError("Unknown sensitivity")
    stem = case if variant == "resolution" else f"{case}-{variant}"
    if any((output / f"{stem}.{suffix}").exists() for suffix in ("json", "csv")):
        raise FileExistsError("Existing pilot output")
    if solver.is_symlink():
        raise ValueError("Symlinked solver")
    solver = solver.resolve(strict=True)
    check_pin(solver, SOLVER_SHA256)
    slips, bounds, probes = SCENARIOS[case]
    units = rectangles(grid_root / CATALOG, slips)
    base = crop(load_etopo(grid_root), bounds)
    grid = base
    if variant == "product":
        grid = crop(load_fine(), bounds)
        if not np.array_equal(grid.lon, base.lon) or not np.array_equal(grid.lat, base.lat):
            raise ValueError("Relief registration mismatch")
    with tempfile.TemporaryDirectory(prefix="sift-") as scratch:
        compute(
            Path(scratch),
            case,
            solver,
            output,
            grid,
            units,
            bounds,
            probes,
            variant,
            stem,
            slips,
            CATALOG_SHA256,
        )


def compute(
    run_root: Path,
    case: str,
    solver: Path,
    output: Path,
    grid: BathymetryGrid,
    units: list[dict[str, float]],
    bounds: tuple[int, int, int, int],
    probes: list[tuple[float, float]],
    variant: str,
    stem: str,
    slips: dict[str, float],
    catalog_pin: str,
    horizon: int = HORIZON_SECONDS,
    regional_mesh: int | None = None,
) -> None:
    sites = {f"p{k}": point for k, point in enumerate(probes, 1)}
    clawpack = importlib.import_module("clawpack")
    if clawpack.__version__ != CLAWPACK_VERSION:
        raise ValueError(f"Use the pinned Clawpack {CLAWPACK_VERSION} source")
    dtopo_module = importlib.import_module("clawpack.geoclaw.dtopotools")
    topo_module = importlib.import_module("clawpack.geoclaw.topotools")
    clawutil = importlib.import_module("clawpack.clawutil.data")
    if not dtopo_module.__file__:
        raise ValueError("Missing GeoClaw source")
    check_pin(Path(dtopo_module.__file__), DTOPO_SHA256)
    topo_file, dtopo_file = run_root / "bathymetry.tt3", run_root / "okada.tt3"
    topo = topo_module.Topography()
    topo.x, topo.y, topo.Z = grid.lon, grid.lat, grid.elevation_m
    topo.write(str(topo_file), topo_type=3, grid_registration="lower")
    fault = dtopo_module.Fault()
    subfaults: list[object] = []
    for unit in units:
        subfault = dtopo_module.SubFault()
        for key, value in unit.items():
            setattr(subfault, key, value)
        subfault.coordinate_specification = "noaa sift"
        subfaults.append(subfault)
    fault.subfaults = subfaults
    moment = sum(row["slip"] * row["mu"] * row["length"] * row["width"] for row in units)
    if not np.isclose(moment, fault.Mo(), rtol=1e-10):
        raise ValueError("Moment mismatch")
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

    seconds = np.arange(0, horizon, REPORT_SAMPLE_SECONDS, dtype=float)
    series: dict[tuple[int, str], FloatArray] = {}
    step_range: dict[int, list[float]] = {}
    depths: dict[int, list[float]] = {}
    west, east, south, north = bounds
    meshes = RESOLUTION_MINUTES if variant == "resolution" else (2,)
    if regional_mesh is not None:
        meshes = (regional_mesh,)
    factor = 0.5 if variant in {"time", "product-time"} else 1.0
    for minutes in meshes:
        run = run_root / f"grid-{minutes}min"
        run.mkdir()
        data = clawutil.ClawRunData("geoclaw", 2)
        model = data.clawdata
        model.lower, model.upper = [west, south], [east, north]
        model.num_cells = [(east - west) * 60 // minutes, (north - south) * 60 // minutes]
        model.num_eqn, model.num_aux, model.capa_index = 3, 3, 2
        model.t0, model.tfinal, model.num_output_times = 0.0, float(horizon), 1
        if regional_mesh is not None:
            model.num_output_times = horizon // 300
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
        data.dtopo_data.dt_max_dtopo = 0.2 * factor
        data.gaugedata.gauges = [
            [k, x, y, 0.0, float(horizon)] for k, (x, y) in enumerate(sites.values(), 1)
        ]
        data.gaugedata.q_out_fields = {k: [0] for k in range(1, len(sites) + 1)}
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
                timeout=1200 if regional_mesh else (135 if horizon == HORIZON_SECONDS else 600),
                check=True,
            )
        frames = sorted(run.glob("fort.t????"))
        if len(frames) != model.num_output_times:
            raise ValueError(f"Unexpected solver frame count: {run}")
        with frames[-1].open(encoding="ascii") as frame:
            if float(frame.readline().split()[0]) != horizon:
                raise ValueError(f"Solver did not reach the final time: {run}")
        for k, name in enumerate(sites, 1):
            series[minutes, name] = probe_series(run / f"gauge{k:05d}.txt", seconds)
        with (run / "gauge00001.txt").open(encoding="utf-8") as gauge:
            times: FloatArray = np.loadtxt(gauge, dtype=np.float64, usecols=1)
        step_range[minutes] = [float(np.diff(times).min()), float(np.diff(times).max())]
        depths[minutes] = []
        for k in range(1, len(sites) + 1):
            with (run / f"gauge{k:05d}.txt").open(encoding="utf-8") as gauge:
                depth: FloatArray = np.loadtxt(gauge, dtype=np.float64, usecols=2)
            if depth.min() < 100:
                raise ValueError("Require continuously offshore probes")
            depths[minutes].append(float(depth.min()))

    topo_pin = hashlib.sha256(topo_file.read_bytes()).hexdigest()
    dz_pin = hashlib.sha256(dtopo_file.read_bytes()).hexdigest()
    if regional_mesh is not None:
        report = {}
    elif variant == "resolution":
        report = {name: compare(series[4, name], series[2, name]) for name in sites}
    else:
        reference = json.loads((output / f"{case}.json").read_text(encoding="utf-8"))
        expected = dict(
            case=case,
            catalog=catalog_pin,
            dtopo_sha256=dz_pin,
            bounds_deg_e_n=list(bounds),
            slip_m=slips,
            horizon_s=horizon,
            solver_sha256=SOLVER_SHA256,
            thresholds_abs_m=list(THRESHOLDS),
            max_normalized_linf=MAX_RELATIVE_GAP,
            max_crossing_gap_s=MAX_GAP_S,
            units_si_deg=units,
            relief=ETOPO_SHA256,
        )
        if any(reference[key] != value for key, value in expected.items()) or (
            (reference["topo_sha256"] == topo_pin) != (variant == "time")
        ):
            raise ValueError("Mismatched source, grid, clock or baseline")
        with (output / f"{case}.csv").open(encoding="utf-8") as traces:
            rows = list(csv.DictReader(traces))
        report = {}
        for name, (x, y) in sites.items():
            selected = [row for row in rows if row["probe"] == name and row["arcmin"] == "2"]
            if [(float(r["lon_e"]), float(r["lat_n"]), int(r["elapsed_s"])) for r in selected] != [
                (x, y, int(t)) for t in seconds
            ]:
                raise ValueError("Mismatched reference probes")
            eta0 = np.array([float(r["eta_m"]) for r in selected], dtype=float)
            report[name] = compare(np.round(series[2, name], 8), eta0)
    edge = np.concatenate(
        (solver_deformation[[0, -1], :].ravel(), solver_deformation[:, [0, -1]].ravel())
    )
    # Conservative spherical distance screen using the smallest in-domain
    # longitude scale. A speed based on maximum initial depth is indicative only.
    nearest = min(
        min(
            (x - west) * np.cos(np.deg2rad(max(abs(south), abs(north)))),
            (east - x) * np.cos(np.deg2rad(max(abs(south), abs(north)))),
            y - south,
            north - y,
        )
        for x, y in probes
    )
    edge_km = float(np.deg2rad(nearest) * 6367.5)
    fast_km = float(np.sqrt(9.81 * -grid.elevation_m.min()) * horizon / 1000)
    metadata = dict(
        case=case,
        catalog=catalog_pin,
        clawpack=CLAWPACK_VERSION,
        solver_sha256=SOLVER_SHA256,
        dtopotools_sha256=DTOPO_SHA256,
        variant=variant,
        order="4′ vs 2′ ETOPO"
        if variant == "resolution"
        else ("GEBCO 2′ vs ETOPO 2′" if variant == "product" else "Half CFL vs baseline ETOPO 2′"),
        target_cfl=0.75 * factor,
        ramp_max_dt_s=0.2 * factor,
        relief=FINE_PIN if variant in {"product", "product-time"} else ETOPO_SHA256,
        source="Candidate SIFT rectangles. Hypothetical slip in m equals listed coefficient.",
        attribution="Independent GeoClaw sensitivity run. No MOST history or observations.",
        convention="noaa sift: bottom center lon/lat, top depth; simultaneous 1 s linear ramp",
        origin="scenario elapsed zero; hypothetical simultaneous vertical Okada motion",
        water="Moving topography, sea level 0 m, nonlinear shallow water, static final slip",
        relief_sampling=(
            "Fixed GMT GEBCO 2025 2′ cell centers, integrated by GeoClaw"
            if variant in {"product", "product-time"}
            else "Fixed ETOPO2v2c cell centers, GeoClaw integrates onto each mesh"
        ),
        case_status="Research sensitivity only; no arrival validation or historical source match",
        probe_directions="lon degrees east (0–360), lat degrees north; approximate eta vs zero m",
        screen="Both thresholds cross in both traces; gap <=60 s; normalized L-inf <=0.20",
        normalization="Max absolute gap divided by max(0.01 m, reference peak absolute eta)",
        reference="ETOPO 2′ target CFL 0.75; sensitivities compare archived 8-decimal m traces",
        solver_options="Uniform sphere; CFL max 1.0; wet/dry 0.001 m; Manning 0.025; no Coriolis",
        model_moment="Assumed rigidity 40 GPa. Mw = 2/3 (log10(moment in N m) - 9.05)",
        slip_scope="Hypothesis only. No inversion, rupture-front delay or publisher equivalence.",
        boundary_screen="Initial-depth proxy only. Quantized deformation may extend to edges.",
        crossing="First absolute sampled exceedance >= threshold, null if absent; not an arrival",
        reporting=(
            f"Linear interpolation of wet samples every 60 s from 0 through {int(seconds[-1])} s"
        ),
        eta_zero_warning="Early crossings can reflect local model deformation at the probe",
        boundaries="Extrapolation on all 4 sides. No absorbing boundary or reflection proof.",
        nearest_probe_to_boundary_lower_km=edge_km,
        max_initial_depth_linear_wave_distance_km=fast_km,
        native_step_range_s_probe1=step_range,
        minimum_model_depth_m_by_grid=depths,
        local_dz_range_m={
            name: [float(np.min(block)), float(np.max(block))]
            for name, (x, y) in sites.items()
            for block in [
                solver_deformation[np.ix_(np.abs(grid.lat - y) < 0.05, np.abs(grid.lon - x) < 0.05)]
            ]
        },
        units_si_deg=units,
        slip_m=slips,
        moment_nm=moment,
        mw=fault.Mw(),
        bounds_deg_e_n=bounds,
        grid_arcmin=meshes,
        relief_arcmin=2,
        horizon_s=horizon,
        report_interval_s=REPORT_SAMPLE_SECONDS,
        thresholds_abs_m=THRESHOLDS,
        max_crossing_gap_s=MAX_GAP_S,
        max_normalized_linf=MAX_RELATIVE_GAP,
        dtopo_range_m=[solver_deformation.min(), solver_deformation.max()],
        edge_max_abs_m=np.abs(edge).max(),
        wet_cell_fraction_abs_dz_unweighted=float(
            np.abs(solver_deformation[grid.elevation_m < 0]).sum()
            / np.abs(solver_deformation).sum()
        ),
        topo_sha256=topo_pin,
        dtopo_sha256=dz_pin,
        comparisons=report,
    )
    if regional_mesh is not None:
        metadata.update(
            order="Regional wave fields, independent runs",
            frame_interval_s=300,
            screen="See regional paired audit",
            reference="ETOPO 4′",
            normalization="No automatic probe acceptance",
        )
    if case == "sasz":
        metadata.update(
            source="Historical SASZ units from Gica Table B4 with NOAA Atico weights.",
            case_status="Independent reconstruction. No historical waveform or arrival validation.",
            slip_scope="Kahului fitted. Apply coefficients as metres without rupture delays.",
        )
    output.mkdir(exist_ok=True, parents=True)
    with (output / f"{stem}.csv").open("x", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["arcmin", "probe", "lon_e", "lat_n", "elapsed_s", "eta_m"])
        for (minutes, name), eta in series.items():
            for t, value in zip(seconds, eta, strict=True):
                writer.writerow([minutes, name, *sites[name], int(t), f"{value:.8f}"])
    with (output / f"{stem}.json").open("x", encoding="utf-8") as handle:
        json.dump(metadata, handle, indent=2, allow_nan=False)
        handle.write("\n")
    print(stem, report, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=SCENARIOS)
    parser.add_argument("--solver", required=True, type=Path)
    parser.add_argument(
        "--variant", choices=("resolution", "product", "time"), default="resolution"
    )
    args = parser.parse_args()
    run_case(
        args.case, args.solver, Path.cwd(), Path("artifacts/eda/story/sift-wave-v1"), args.variant
    )
