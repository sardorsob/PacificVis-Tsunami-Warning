"""Area-weighted diagnostics for paired model times, not observations."""

import numpy as np
from numpy.typing import NDArray

from analysis.story.bathymetry import FloatArray
from scripts.story.benchmark_bathymetry import Row
from scripts.story.travel_probes import HORIZON_SECONDS


def gap_min(a: float, b: float) -> float:
    """Return B minus A in minutes; positive means B is later."""
    return (b - a) / 60


def tally(row: Row, name: str, mask: NDArray[np.bool_], weights: FloatArray) -> None:
    """Record geographic stratum count and area for a mask."""
    row[f"{name}_count"] = int(mask.sum())
    row[f"{name}_area_km2"] = float(weights[mask].sum())


def summarize(a: FloatArray, b: FloatArray, weights: FloatArray) -> Row:
    """Compare coincident float64 elapsed seconds using stratum areas in km²."""
    if a.shape != b.shape or a.shape != weights.shape:
        raise ValueError("Times and weights must have the same shape")
    if not np.all(np.isfinite(weights) & (weights > 0)):
        raise ValueError("Stratum areas must be finite and positive")
    a_finite, b_finite = np.isfinite(a), np.isfinite(b)
    common = a_finite & b_finite
    a_horizon, b_horizon = a_finite & (a <= HORIZON_SECONDS), b_finite & (b <= HORIZON_SECONDS)
    row: Row = {"total_count": weights.size, "total_area_km2": float(weights.sum())}
    for suffix, left, right in (
        ("finite", a_finite, b_finite),
        ("within_30h", a_horizon, b_horizon),
    ):
        for key, mask in (
            ("both", left & right),
            ("a_only", left & ~right),
            ("b_only", right & ~left),
            ("neither", ~(left | right)),
        ):
            tally(row, f"{key}_{suffix}", mask, weights)
    tally(row, "both_finite_neither_within_30h", common & ~(a_horizon | b_horizon), weights)

    change_s = b[common] - a[common]
    absolute_s, paired_area = np.abs(change_s), weights[common]
    for key, mask in (
        ("0_to_lt5", absolute_s < 300),
        ("5_to_lt15", (absolute_s >= 300) & (absolute_s < 900)),
        ("15_to_lt30", (absolute_s >= 900) & (absolute_s < 1800)),
        ("30_to_60", (absolute_s >= 1800) & (absolute_s <= 3600)),
        ("gt60", absolute_s > 3600),
    ):
        tally(row, f"gap_{key}", mask, paired_area)
    row.update(signed_mean_min=None, absolute_mean_min=None, absolute_p90_min=None)
    if change_s.size:
        order = np.argsort(absolute_s)
        cumulative = np.cumsum(paired_area[order])
        # Inverse weighted empirical CDF: first stratum reaching 90% of paired area.
        index = np.count_nonzero(cumulative < 0.90 * cumulative[-1])
        row.update(
            signed_mean_min=float(np.average(change_s / 60, weights=paired_area)),
            absolute_mean_min=float(np.average(absolute_s / 60, weights=paired_area)),
            absolute_p90_min=float(absolute_s[order[index]] / 60),
        )
    return row
