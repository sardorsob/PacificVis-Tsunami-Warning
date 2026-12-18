"""Synthetic difference, coverage and closure gates for fixed NOAA controls."""

import numpy as np
import pytest

from scripts.story import benchmark_bathymetry as ce8
from scripts.story import compare_noaa_routing as routing


def test_closed_field_may_slow_or_disconnect_but_not_open_or_speed_paths() -> None:
    native = np.array([[0.0, 7.0, np.inf], [2.0, 4.0, 5.0]])
    cut = np.array([[0.0, np.inf, np.inf], [1.999999, 8.0, 5.0]])
    check = routing.check_closure(native, cut, chunk_rows=1)
    assert check["newly_unreachable_cells"] == 1
    assert check["max_speedup_seconds"] == pytest.approx(1e-6)
    cut[0, 2] = 99.0
    with pytest.raises(ValueError, match="reachable"):
        routing.check_closure(native, cut, chunk_rows=1)
    cut[0, 2] = np.inf
    cut[1, 1] = 1.0
    with pytest.raises(ValueError, match="faster"):
        routing.check_closure(native, cut, chunk_rows=1)


def test_early_pacific_wrap_and_pair_support_distinguish_lost_samples() -> None:
    lengths = np.array([1.0, 2.0, 3.0, 4.0, 5.0]) * 1000
    control = ce8.Control(
        "synthetic",
        0.0,
        0.0,
        ce8.LineSamples(np.array([170.0, -161.0, -160.0, 150.0, 175.0]), np.zeros(5), lengths),
        np.array([1, 2, 2, 2, 11]),
        frozenset({1, 2, 11}),
        {},
    )
    values = np.array([55.0, 125.0, 120.0, 120.0, 660.0])
    prediction = {
        (routing.GEBCO, "app"): values,
        (routing.GEBCO, "cut"): np.array([65.0, np.inf, 120.0, 120.0, 660.0]),
        (routing.ETOPO, "app"): values + 1,
        (routing.ETOPO, "cut"): values + 2,
    }
    _, windows, pairs = routing.summarize(control, prediction, "closure")
    by_variant = {
        (r["grid"], r["scenario"], r["support"]): r
        for r in windows
        if r["slice"] == "early_pacific"
    }
    assert by_variant[routing.GEBCO, "app", "individual"]["length_km_valid"] == 3.0
    assert by_variant[routing.ETOPO, "app", "common"]["length_km_valid"] == 1.0
    pair = next(r for r in pairs if r["slice"] == "early_pacific" and r["grid"] == routing.GEBCO)
    assert pair["length_km_newly_unreachable"] == 2.0
    assert pair["sample_count_newly_unreachable"] == 1
    assert pair["paired_signed_shift_min"] == 10.0
    assert pair["common_signed_shift_min"] == 10.0
