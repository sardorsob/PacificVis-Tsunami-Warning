"""Synthetic support and replay checks for the 1′ nesting experiment."""

import numpy as np
import pytest

from analysis.story.bathymetry import BathymetryGrid
from scripts.story import benchmark_bathymetry as ce8
from scripts.story import nested_australia as nested


def test_boundary_seeds_require_finite_parent_and_two_wet_pixels() -> None:
    parent_axis = np.array([0.05, 0.15, 0.25])
    parent_z = np.full((3, 3), -100.0)
    parent_z[0, 2] = 0.0
    parent = BathymetryGrid(parent_axis, parent_axis, parent_z)
    field = np.arange(9.0).reshape(3, 3)
    field[2, 2] = np.inf
    fine_axis = (np.arange(18) + 0.5) / 60
    fine_z = np.full((18, 18), -100.0)
    fine_z[0, 6] = 0.0
    fine = BathymetryGrid(fine_axis, fine_axis, fine_z)
    seeds = nested.boundary_values(parent, field, fine, 1)
    assert seeds[0, 5] == 0.0
    assert np.isinf(seeds[0, 6])  # dry 1′ pixel
    assert seeds[0, 7] == 1.0
    assert np.isinf(seeds[0, 16])  # dry 6′ pixel
    assert np.isinf(seeds[17, 16])  # infinite parent time
    assert np.all(np.isinf(seeds[1:-1, 1:-1]))
    assert nested.seed_counts(seeds) == {
        "seed_south": 11,
        "seed_north": 12,
        "seed_west": 18,
        "seed_east": 6,
        "seed_total": 45,
    }


def test_replay_requires_identical_reachability_and_small_time_error() -> None:
    parent = np.array([[0.0, 2.0], [np.inf, 3.0]])
    assert nested.check_replay(parent, parent + 1e-6) == pytest.approx(1e-6)
    with pytest.raises(ValueError, match="reachability"):
        nested.check_replay(parent, np.array([[0.0, 2.0], [9.0, 3.0]]))
    with pytest.raises(ValueError, match="tolerance"):
        nested.check_replay(parent, parent + 0.01)


def test_pairs_all_use_the_same_inset_support() -> None:
    samples = ce8.LineSamples(
        np.array([140.0, 142.0, 144.0, 148.0]),
        np.full(4, -15.0),
        np.array([1000.0, 3000.0, 5000.0, 7000.0]),
    )
    base = nested.Variant(np.full(4, 1800.0), {})
    variants = dict.fromkeys(nested.VARIANTS, base)
    variants["wide_native"] = nested.Variant(np.array([1810.0, 1780.0, 1830.0, 1840.0]), {})
    variants["inset_native"] = nested.Variant(np.array([1820.0, 1780.0, 1830.0, np.inf]), {})
    variants["inset_replicated_6min"] = nested.Variant(
        np.array([1800.0, 1800.0, np.inf, np.inf]),
        {},
    )
    rows = nested.summarize("synthetic", samples, variants)
    assert all(row["common_length_km"] == 4.0 for row in rows)
    assert all(row["region_length_km"] == 16.0 for row in rows)
    assert all(row["removed_outside_inset_length_km"] == 7.0 for row in rows)
    wide = next(row for row in rows if row["variant"] == "wide_native")
    assert wide["own_valid_length_km"] == 16.0
    assert wide["common_signed_mean_min"] == -12.5
    assert wide["paired_absolute_shift_min"] == 17.5
    pair = next(row for row in rows if row["paired_reference"] == "wide_native")
    assert pair["paired_signed_shift_min"] == 2.5
