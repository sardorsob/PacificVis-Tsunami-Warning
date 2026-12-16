"""Synthetic checks of matched geographic-stratum accounting."""

import numpy as np
import pytest

from scripts.story.screen_pacific_models import probe_axes, screening_metrics


def test_strata_include_equal_centers_and_polar_area() -> None:
    lon, lat, area = probe_axes()
    assert (len(lat), len(lon), len(area)) == (180, 360, 64800)
    assert (lon[0], lon[-1], lat[0], lat[-1]) == pytest.approx((-179.45, 179.55, -89.45, 89.55))
    assert area[0] == pytest.approx(area[-1])
    assert area[0] > 0
    assert area.sum() == pytest.approx(510064471.909788)


def test_late_arrivals_are_in_matched_mean_but_not_within_30_hours() -> None:
    area = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    gebco = np.array([1.0, 1800.0, 2000.0, 2000.0, np.inf]) * 60
    etopo = np.array([3.0, 1801.0, 1799.0, 2010.0, 100.0]) * 60
    metrics = screening_metrics(gebco, etopo, area)
    assert metrics["common_finite_count"] == 4
    assert metrics["both_within_30h_count"] == 1
    assert metrics["gebco_only_within_30h_count"] == 1
    assert metrics["etopo_only_within_30h_count"] == 2
    assert metrics["neither_within_30h_common_count"] == 1
    assert metrics["etopo_minus_gebco_mean_min"] == pytest.approx(-55.9)
    assert metrics["absolute_mean_difference_min"] == pytest.approx(64.7)
