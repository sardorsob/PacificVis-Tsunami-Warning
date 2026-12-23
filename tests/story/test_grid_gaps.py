"""Verify product and scale differences on independently counted probes."""

import numpy as np
import pytest

from analysis.story.grid_gaps import gap_min, summarize
from scripts.story.audit_grid_gaps import probe_product


def test_direction() -> None:
    assert gap_min(600, 300) == -5


def test_swap() -> None:
    a = np.array([600.0, 0.0])
    b = np.array([300.0, 600.0])
    weights = np.array([1.0, 3.0])
    ab = summarize(a, b, weights)
    ba = summarize(b, a, weights)
    assert ab["signed_mean_min"] == 6.25
    assert ba["signed_mean_min"] == -6.25
    assert ab["absolute_mean_min"] == ba["absolute_mean_min"] == 8.75
    assert ab["absolute_p90_min"] == ba["absolute_p90_min"] == 10


def test_tie() -> None:
    row = summarize(np.array([0.0]), np.array([0.0]), np.array([1.0]))
    assert row["signed_mean_min"] == 0
    assert row["gap_0_to_lt5_count"] == 1


def test_empty() -> None:
    row = summarize(np.array([np.nan, 0.0]), np.array([0.0, np.inf]), np.ones(2))
    assert row["signed_mean_min"] is None
    assert row["absolute_mean_min"] is None
    assert row["absolute_p90_min"] is None
    assert row["both_finite_count"] == 0


def test_coverage_and_horizon_partition_all_probes() -> None:
    a = np.array([108000.0, 0.0, np.inf, np.inf, 108001.0, 108001.0])
    b = np.array([108000.0, np.inf, 0.0, np.inf, 108001.0, np.inf])
    row = summarize(a, b, np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0]))
    assert row["total_count"] == 6
    assert row["total_area_km2"] == 21
    assert [row[f"{key}_finite_count"] for key in ("both", "a_only", "b_only", "neither")] == [
        2, 2, 1, 1
    ]
    assert [row[f"{key}_within_30h_count"] for key in ("both", "a_only", "b_only", "neither")] == [
        1, 1, 1, 3
    ]
    assert row["neither_within_30h_area_km2"] == 15
    assert row["both_finite_neither_within_30h_count"] == 1


def test_p90_and_bands_use_unrounded_differences() -> None:
    b = np.array([299.999, 300.0, 900.0, 1800.0, 3600.0, 3600.001])
    row = summarize(np.zeros(6), b, np.array([1.0, 1.0, 1.0, 1.0, 5.0, 1.0]))
    assert row["absolute_p90_min"] == 60
    assert [row[f"gap_{band}_count"] for band in (
        "0_to_lt5", "5_to_lt15", "15_to_lt30", "30_to_60", "gt60"
    )] == [1, 1, 1, 2, 1]


def test_reject_nonpositive_weights() -> None:
    with pytest.raises(ValueError, match="positive"):
        summarize(np.zeros(1), np.zeros(1), np.zeros(1))


def test_probe_masks_distinguish_dry_missing_disconnected_and_wrap() -> None:
    lon, lat = np.arange(-179.5, 180), np.arange(-89.5, 90)
    shape = (lat.size, lon.size)
    wet = np.ones(shape, dtype=bool)
    missing = np.zeros(shape, dtype=bool)
    missing[89, 359] = True
    wet[89, [359, 358]] = False
    seconds = np.full(shape, 60.0)
    seconds[89, [1, 358, 359]] = np.inf
    _, row = probe_product(
        lon, lat, wet, missing, seconds,
        lon[[0, 1, 358, 359]], lat[[89]], np.array([1.0, 2.0, 3.0, 4.0]),
    )
    assert row["dry_count"] == 1
    assert row["missing_count"] == 1
    assert row["wet_unreachable_count"] == 1
    assert row["wet_reachable_count"] == 1
    assert row["coastal_wet_area_km2"] == 1  # The first probe neighbors missing across the seam.
