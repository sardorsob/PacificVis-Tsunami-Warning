"""Offline scientific and geographic checks for the offshore sample diagnostic."""
from __future__ import annotations

from dataclasses import replace
from fractions import Fraction

import numpy as np
import pytest

from analysis.story.bathymetry import BathymetryGrid
from scripts.story.finite_fault_formats import DeformationPoint
from scripts.story.offshore_source import (
    cell_at,
    count_subset,
    native_values,
    sample,
    sample_event,
    verify_grid,
)


def grid(minutes: int, west: float = 2, east: float = -15) -> BathymetryGrid:
    cols, rows = 21_600 // minutes, 10_800 // minutes
    longitude = -180 + (np.arange(cols, dtype=np.float64) + 0.5) * minutes / 60
    latitude = -90 + (np.arange(rows, dtype=np.float64) + 0.5) * minutes / 60
    row = np.where(longitude < 0, west, east)
    return BathymetryGrid(longitude, latitude, np.broadcast_to(row, (rows, cols)))


def points() -> list[DeformationPoint]:
    return [
        DeformationPoint((x - 10) / 5, 4 + y / 10, 0, 0, 0.5 if x < 10 else -0.125)
        for x in range(20) for y in range(20)
    ]


def test_containing_edge_and_dateline_and_missing_vs_dry() -> None:
    g = grid(6, -32768, 0)
    verify_grid(g, 6)
    assert cell_at(g, Fraction(0), Fraction(0), 6).state == "dry"
    assert cell_at(g, Fraction(-1, 1000), Fraction(0), 6).state == "nodata"
    assert cell_at(g, Fraction(-180), Fraction(0), 6) == cell_at(g, Fraction(180), Fraction(0), 6)
    assert cell_at(g, Fraction(-181), Fraction(0), 6) == cell_at(g, Fraction(179), Fraction(0), 6)
    assert cell_at(g, Fraction(0), Fraction(90), 6).row == 1799
    with pytest.raises(ValueError, match="domain"):
        cell_at(g, Fraction(0), Fraction(91), 6)


def test_grid_fails_closed_for_reversed_latitude_or_bad_registration() -> None:
    g = grid(6)
    with pytest.raises(ValueError, match="registration"):
        verify_grid(replace(g, lat=g.lat[::-1]), 6)
    with pytest.raises(ValueError, match="registration"):
        verify_grid(replace(g, lon=g.lon + 0.05), 6)


def test_joint_rounding_requires_same_coordinate_for_both_grids() -> None:
    p = DeformationPoint(0, 5, 0, 0, 0.25)
    opposite = sample({"gebco": grid(6), "etopo": grid(2, -1, 2)}, p, Fraction(1))
    assert opposite.gebco.state == "wet"
    assert opposite.etopo.state == "dry"
    assert not opposite.both_wet_any
    concordant = sample({"gebco": grid(6), "etopo": grid(2)}, p, Fraction(1))
    assert concordant.both_wet and concordant.both_wet_any and not concordant.both_wet_all
    assert concordant.gebco_rounding_cell_change and concordant.etopo_rounding_cell_change


def test_dry_peak_normalizes_wet_samples_and_thresholds_are_nested_inclusive() -> None:
    samples = sample_event({"gebco": grid(6), "etopo": grid(2)}, points(), 5, 0)
    assert len(samples) == 400
    assert all(s.ratio == Fraction(1, 4) for s in samples[200:])
    assert count_subset(samples, 10)["both_wet"] == 200
    assert count_subset(samples, 25)["both_wet"] == 200
    assert count_subset(samples, 25)["sample_count"] == 400
    assert count_subset(samples, 50)["both_wet"] == 0
    assert count_subset(samples, 50)["sample_count"] == 200


@pytest.mark.parametrize("invalid", [float("nan"), float("inf"), -32768, 999, -9999])
def test_nonfinite_and_suspicious_col6_values_hold_whole_event(invalid: float) -> None:
    source = points()
    source[0] = replace(source[0], column6_native=invalid)
    with pytest.raises(ValueError, match="nonfinite or suspicious"):
        native_values(source, 5, 0)


def test_undefined_peak_axis_mixup_and_duplicate_hold_whole_event() -> None:
    source = points()
    with pytest.raises(ValueError, match="zero"):
        native_values([replace(p, column6_native=0) for p in source], 5, 0)
    with pytest.raises(ValueError, match="geography"):
        native_values([
            replace(p, latitude=p.longitude, longitude=p.latitude) for p in source
        ], 5, 0)
    source[1] = source[0]
    with pytest.raises(ValueError, match="uniqueness"):
        native_values(source, 5, 0)
