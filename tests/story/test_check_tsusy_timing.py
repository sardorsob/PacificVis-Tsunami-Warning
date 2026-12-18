"""Tests for matched-support diagnostics; synthetic seconds and native levels."""

import numpy as np
import pytest

from analysis.story.bathymetry import BathymetryGrid
from scripts.story import check_tsusy_timing as timing


def test_native_wrap_and_axis_order_preserve_missing_zero_and_nonfinite() -> None:
    grid = np.full((2700, 1165), np.nan)
    grid[0, 582] = 0
    grid[1, 582] = 2
    grid[2699, 582] = -np.inf
    grid[3, 582] = -2
    lon = np.array([-330.0, 30.14, 29.86, 30.4])
    got = timing.native_sample(grid, 30, lon, np.zeros_like(lon))
    np.testing.assert_allclose(got, [0.0, 2.0, np.nan, np.nan])
    with pytest.raises(ValueError):
        timing.native_sample(grid.T, 30, lon, np.zeros_like(lon))


def test_strata_precedence_and_fixed_boundaries() -> None:
    d = np.array([499.0, 500.0, 500.0, 500.0, 500.0])
    fine = np.array([1.0, 199.0, 200.0, 2000.0, 2500.0])
    coarse = np.array([1.0, 300.0, 300.0, 2000.0, 1500.0])
    zones = timing.strata(d, fine, coarse, np.full(5, 140.0), np.full(5, -18.0))
    assert [
        np.flatnonzero(zones[s]).tolist() for s in ("near", "shallow", "deep", "intermediate")
    ] == [[0], [1], [3], [2, 4]]
    assert zones["north_australia"].all()


def test_support_before_ih_filter_and_signed_deltas_in_minutes() -> None:
    levels = np.array([1.0, 2.0, np.nan, 0.0, 25.0, 1.0])
    fine = np.array([7200.0, 3600.0, 0.0, 3600.0, 86400.0, 86401.0])
    coarse = np.array([3600.0, np.inf, 3600.0, 3600.0, 82800.0, 0.0])
    row = timing.metrics(levels, fine, coarse, np.zeros(6))
    assert row["reference_n"] == 4 and row["paired_n"] == 3
    assert row["ih_n"] == 5 and row["ih_outside_n"] == 2
    assert row["signed_median_min"] == -60 and row["abs_median_min"] == 60
    assert row["coarse_abs_median_min"] == 60 and row["fmm_abs_median_min"] == 60
    assert row["ruler_abs_median_min"] == 60


def test_no_common_support_is_not_a_perfect_score() -> None:
    row = timing.metrics(np.array([np.nan]), np.zeros(1), np.zeros(1), np.zeros(1))
    assert row["reference_n"] == 1 and row["paired_n"] == 0
    assert row["abs_median_min"] == "unknown"


def test_dry_source_and_compound_event_do_not_use_a_nearby_wet_seed() -> None:
    depth = np.full((2, 4), -4000.0)
    depth[1, 2] = 1.0
    g = BathymetryGrid(np.array([-135.0, -45.0, 45.0, 135.0]), np.array([-45.0, 45.0]), depth)
    assert timing.seed_status("usp000h2g9", (g, g), -35.0, 1.0) == "compound_hold"
    assert timing.seed_status("usp0008rpa", (g, g), -35.0, 1.0) == "slump_hold"
    assert timing.seed_status("usp000bbpf", (g, g), -35.0, 1.0) == "paired"
    assert timing.seed_status("dry", (g, g), 1.0, 1.0) == "dry_or_missing_6_10"


def test_target_sampling_handles_cell_edge_ties() -> None:
    lon, lat = timing.lattice()
    assert lon.size == lat.size == 43200
    assert (lon.min(), lon.max(), lat.min(), lat.max()) == (-179.5, 179.5, -59.5, 59.5)
    for resolution, first in ((6, 5), (10, 3)):
        rows, columns = timing.indices(resolution)
        assert (rows[0], columns[0]) == (30 * (60 // resolution) + first, first)
