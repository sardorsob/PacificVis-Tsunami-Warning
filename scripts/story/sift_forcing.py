"""Compare hypothetical 1 m GeoClaw source rectangles with current NOAA native nodes."""

import json
from importlib import import_module
from pathlib import Path
from typing import Any

import numpy as np

from scripts.story.sift_pilot import RAW, WEIGHTS, run
from scripts.story.sift_wave import DTOPO_SHA256, SCENARIOS, check_pin, rectangles


def compare() -> dict[str, Any]:
    units = run()["units"]
    dt = import_module("clawpack.geoclaw.dtopotools")
    if dt.__file__ is None:
        raise ValueError("Unknown GeoClaw implementation")
    check_pin(Path(dt.__file__), DTOPO_SHA256)
    results: dict[str, Any] = {}
    for case, weights in WEIGHTS.items():
        names = {units[f"{k}-3.nc"]["catalog_id"]: v for k, v in weights.items()}
        if names != SCENARIOS[case][0]:
            raise ValueError("Source IDs or weights changed")
        for stem in weights:
            name = f"{stem}-3.nc"
            uid = units[name]["catalog_id"]
            sub = dt.SubFault()
            sub.coordinate_specification = "noaa sift"
            for key, value in rectangles(RAW / "info_sz.dat", {uid: 1.0})[0].items():
                setattr(sub, key, value)
            with import_module("scipy.io").netcdf_file(RAW / name, mmap=False) as f:
                v = f.variables
                x, y = v["grid_lon"][:].astype(float), v["grid_lat"][:].astype(float)
                sub.okada(x, y)
                m = v["bathymetry"][:] >= 20
                a = sub.dtopo.dZ[-1][m]
                b = -v["deformation"][:].astype(float)[m]
                if (
                    not np.isfinite(a).all()
                    or not np.isfinite(b).all()
                    or len(a) != units[name]["depth_ge_20m"]
                ):
                    raise ValueError("Missing common support")
                gap = np.asarray(a - b, dtype=np.float64)
                results[uid] = dict(
                    case=case,
                    wet_nodes=len(a),
                    slip_m=1,
                    unweighted_node_correlation=float(np.corrcoef(a, b)[0, 1]),
                    maximum_absolute_gap_m=float(np.max(abs(gap))),
                    rms_node_gap_m=float(np.sqrt(np.mean(gap**2))),
                    geoclaw_peak_m=float(np.max(abs(a))),
                    noaa_peak_m=float(np.max(abs(b))),
                )
    return results


if __name__ == "__main__":
    print(json.dumps(compare(), allow_nan=False, sort_keys=True, indent=2))
