"""Shared area-weighted diagnostics for paired point-source travel times."""

import numpy as np

from analysis.story.bathymetry import EARTH_RADIUS_M, BathymetryGrid, FloatArray
from scripts.story import benchmark_bathymetry as ce8

HORIZON_SECONDS = 30 * 3600
PAIR_KEYS = (
    "common_finite",
    "both_within_30h",
    "gebco_only_within_30h",
    "etopo_only_within_30h",
    "neither_within_30h_common",
)
PAIR_MEANS = ("etopo_minus_gebco_mean_min", "absolute_mean_difference_min")


def probe_axes() -> tuple[FloatArray, FloatArray, FloatArray]:
    """Return coincident grid centers at offset 0.55° and exact stratum areas."""
    lon = np.arange(-180, 180, dtype=np.float64) + 0.55
    lat = np.arange(-90, 90, dtype=np.float64) + 0.55
    edges = np.radians(np.arange(-90, 91, dtype=np.float64))
    row_area_km2 = (EARTH_RADIUS_M / 1000) ** 2 * np.radians(1) * np.diff(np.sin(edges))
    return lon, lat, np.repeat(row_area_km2, len(lon))


def screening_metrics(gebco: FloatArray, etopo: FloatArray, area: FloatArray) -> ce8.Row:
    """Area-weight paired times on all common finite strata, including after 30 h."""
    finite = np.isfinite(gebco) & np.isfinite(etopo)
    g30, e30 = gebco <= HORIZON_SECONDS, etopo <= HORIZON_SECONDS
    masks = (finite, g30 & e30, g30 & ~e30, e30 & ~g30, finite & ~g30 & ~e30)
    metrics: ce8.Row = {}
    for key, mask in zip(PAIR_KEYS, masks, strict=True):
        metrics[f"{key}_count"] = int(mask.sum())
        metrics[f"{key}_area_km2"] = float(area[mask].sum())
    diff = (etopo[finite] - gebco[finite]) / 60
    weights = area[finite]
    metrics[PAIR_MEANS[0]] = float(np.average(diff, weights=weights)) if finite.any() else None
    metrics[PAIR_MEANS[1]] = float(np.average(abs(diff), weights=weights)) if finite.any() else None
    return metrics


def sample_grid(
    grid: BathymetryGrid,
    lon: FloatArray,
    lat: FloatArray,
    area: FloatArray,
) -> tuple[ce8.Ints, ce8.Ints, int, float]:
    """Require all probe locations to coincide with native pixel centers."""
    y, x = ce8.containing_pixels(grid, np.tile(lon, len(lat)), np.repeat(lat, len(lon)))
    if not (
        np.allclose(grid.lon[x], np.tile(lon, len(lat)), atol=1e-10, rtol=0)
        and np.allclose(grid.lat[y], np.repeat(lat, len(lon)), atol=1e-10, rtol=0)
    ):
        raise ValueError("Geographic strata probes do not coincide with grid centers")
    z = grid.elevation_m[y, x]
    wet = np.isfinite(z) & (z < 0)
    return y, x, int(wet.sum()), float(area[wet].sum())
