"""Synthetic depth substitution, support and accounting controls."""

import numpy as np

from analysis.story.bathymetry import BathymetryGrid
from scripts.story.benchmark_bathymetry import Control, LineSamples
from scripts.story.torres_depth_test import source_component, summarize, swap_depths


def test_repeat_preserves_mask_and_outside_cells() -> None:
    fine = BathymetryGrid(
        139.9 + (np.arange(126) + 0.5) / 30,
        -11.1 + (np.arange(66) + 0.5) / 30,
        np.full((66, 126), -9.0),
    )
    coarse = BathymetryGrid(
        140 + (np.arange(40) + 0.5) / 10,
        -11 + (np.arange(20) + 0.5) / 10,
        np.full((20, 40), -13.0),
    )
    coarse.elevation_m[0, 0] = 0
    fine.elevation_m[3, 6] = 0
    fine.elevation_m[4, 6] = np.nan
    original = fine.elevation_m.copy()
    changed, record = swap_depths(fine, coarse)
    assert record["changed_cells"] == 60 * 120 - 9 - 2
    assert record["mean_depth_change_m"] == 4
    assert changed.elevation_m[5, 6] == -13
    assert changed.elevation_m[3, 3] == -9
    assert changed.elevation_m[0, 0] == -9
    assert changed.elevation_m[3, 6] == 0
    assert np.isnan(changed.elevation_m[4, 6])
    np.testing.assert_array_equal(fine.elevation_m, original)


def test_component_uses_four_neighbors_and_wraps_between_wet_seam_pixels() -> None:
    z = np.array([[-1, 0, 0, -1], [0, -1, 0, -1], [0, 0, -1, 0]], dtype=float)
    connected = source_component(z, (0, 0))
    expected = np.array(
        [[True, False, False, True], [False, False, False, True], [False, False, False, False]]
    )
    np.testing.assert_array_equal(connected, expected)


def test_hourly_and_pooled_use_identical_matched_support() -> None:
    controls = Control(
        "synthetic",
        179,
        0,
        LineSamples(np.full(5, 140.0), np.full(5, -12.0), np.full(5, 1000.0)),
        np.array([15, 15, 15, 15, 30]),
        frozenset({15, 30}),
        {},
    )
    statuses = np.array([True, False, False, False, True])
    rows = summarize(
        controls,
        np.zeros(5, dtype=np.int64),
        np.array([0, 1, 2, 3, 0]),
        np.array([-4, 0, -4, np.nan, -4]),
        statuses,
        np.array([898, np.inf, np.inf, np.inf, 1802]),
        np.array([899, np.inf, np.inf, np.inf, 1806]),
    )
    assert len(rows) == 17
    first, pool = rows[0], rows[-1]
    for state in ("finite", "dry", "disconnected", "nodata"):
        assert first[f"{state}_count"] == 1
        assert first[f"{state}_length_km"] == 1
    assert pool["finite_count"] == 2
    assert pool["finite_unique_target_cells"] == 1
    assert pool["native_signed_mean_min"] == 0
    assert pool["substituted_mae_min"] == 3.5
    assert pool["shift_signed_mean_min"] == 2.5
