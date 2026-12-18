"""Focused checks of the fixed two-by-two concordance contract."""

import numpy as np
import pytest

from scripts.story import benchmark_bathymetry as ce8
from scripts.story import benchmark_refinement as ce12


def test_four_way_support_and_region_exclude_different_samples() -> None:
    control = ce8.Control(
        "synthetic",
        132.0,
        -17.0,
        ce8.LineSamples(
            np.array([130.0, 140.0, 145.0, 150.0, 135.0]),
            np.array([-20.0, -15.0, -10.0, -15.0, -15.0]),
            np.array([1000.0, 3000.0, 2000.0, 2000.0, 1000.0]),
        ),
        np.array([30, 30, 30, 30, 29]),
        frozenset({29, 30}),
        {},
    )
    base = ce12.SampledResult(
        np.array([1810.0, 1780.0, 1800.0, 1800.0, 1740.0]),
        np.zeros(5, dtype=bool),
        False,
    )
    results = {key: base for key in ce12.CONFIGURATIONS}
    results[6, "fmm"] = ce12.SampledResult(
        np.array([1790.0, np.inf, 1800.0, 1800.0, 1740.0]),
        np.array([False, True, False, False, False]),
        False,
    )
    hourly, event, regional = ce12.summarize_control(control, results)
    rows = {(row["support"], row["resolution_arcmin"], row["method"]): row for row in regional}
    assert len(hourly) == 30 * 8
    assert len(event) == 8
    assert rows["individual", 10, "d8"]["signed_mean_min"] == -12.5
    assert rows["individual", 10, "d8"]["mae_min"] == 17.5
    assert rows["common", 10, "d8"]["sample_count_total"] == 2
    assert rows["common", 10, "d8"]["length_km_valid"] == 1
    assert rows["common", 10, "d8"]["length_km_excluded_by_common"] == 3
    assert rows["common", 6, "fmm"]["length_km_target_dry"] == 3


def test_ce8_parity_rejects_changed_counts_moments_and_na() -> None:
    old = dict(
        event_id="synthetic",
        hour="30",
        method="bathymetry_10arcmin",
        support="individual",
        sample_count_total="5",
        sample_count_valid="3",
        length_km_total="9",
        length_km_valid="6",
        signed_mean_min="-1",
        mae_min="2",
        p90_absolute_min="3",
    )
    new: ce8.Row = dict(
        event_id="synthetic",
        hour=30,
        method="d8",
        resolution_arcmin=10,
        support="individual",
        sample_count_total=5,
        sample_count_valid=3,
        length_km_total=9.0,
        length_km_valid=6.0,
        signed_mean_min=-1.0,
        mae_min=2.0000001,
        p90_absolute_min=3.0,
    )
    ce12.verify_parity([new], [old])
    for key, unexpected in (
        ("sample_count_valid", 2),
        ("signed_mean_min", None),
        ("mae_min", 2.01),
    ):
        with pytest.raises(ValueError, match=key):
            ce12.verify_parity([new | {key: unexpected}], [old])
    with pytest.raises(ValueError, match="identities"):
        ce12.verify_parity([], [old])


def test_dry_source_is_not_counted_as_a_disconnected_wet_path() -> None:
    coordinate = np.array([0.0, 1.0, 2.0])
    control = ce8.Control(
        "synthetic",
        0.0,
        0.0,
        ce8.LineSamples(coordinate, coordinate, np.array([1000.0, 3000.0, 2000.0])),
        np.array([1, 1, 1]),
        frozenset({1}),
        {},
    )
    target_dry = np.array([False, False, True])
    base = ce12.SampledResult(np.array([60.0, np.inf, np.inf]), target_dry, False)
    results = {key: base for key in ce12.CONFIGURATIONS}
    results[6, "fmm"] = ce12.SampledResult(np.full(3, np.inf), target_dry, True)
    _, summaries, _ = ce12.summarize_control(control, results)
    rows = {(row["support"], row["resolution_arcmin"], row["method"]): row for row in summaries}
    dry_source = rows["individual", 6, "fmm"]
    assert dry_source["length_km_source_dry"] == 4
    assert dry_source["length_km_target_dry"] == 2
    assert dry_source["length_km_disconnected"] == 0
    seeded = rows["individual", 10, "d8"]
    assert seeded["length_km_source_dry"] == 0
    assert seeded["length_km_disconnected"] == 3
    assert seeded["length_km_valid"] == 1
