import numpy as np

from scripts.story.check_travel_controls import summarize_controls


def test_support_keeps_late_times_and_separates_coast_and_missing():
    rows = summarize_controls(
        np.array([1, 1, 30, 30]),
        np.array([1000.0, 2000.0, 3000.0, 4000.0]),
        {
            "gebco": np.array([3600.0, 3600.0, 112000.0, np.nan]),
            "etopo": np.array([3600.0, 7201.0, 113000.0, 108000.0]),
            "great_circle_4000m": np.array([3600.0, 3600.0, 108000.0, 108000.0]),
        },
        {"gebco": np.array([True, False, False, False]), "etopo": np.zeros(4, dtype=bool)},
    )
    row = next(
        r
        for r in rows
        if r["method"] == "gebco" and r["support"] == "display" and r["hours"] == "1-30"
    )
    assert row["sample_count_valid"] == 1
    assert row["length_km_valid"] == 3
    assert row["length_km_total"] == 10
    assert row["signed_mean_min"] == (112000 - 108000) / 60


def test_inclusive_spread_boundary_and_empty_hold_are_explicit():
    for g, expected in [(np.array([3600.0]), 1), (np.array([np.nan]), 0)]:
        rows = summarize_controls(
            np.array([1]),
            np.array([2000.0]),
            {"gebco": g, "etopo": np.array([7200.0]), "great_circle_4000m": np.array([3600.0])},
            {"gebco": np.array([False]), "etopo": np.array([False])},
        )
        selected = next(
            r
            for r in rows
            if r["method"] == "etopo" and r["support"] == "display" and r["hours"] == "1-30"
        )
        assert selected["sample_count_valid"] == expected
        assert selected["length_km_total"] == 2
        if expected == 0:
            assert selected["mae_min"] is None
