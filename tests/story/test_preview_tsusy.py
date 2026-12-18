import numpy as np
import pytest

from scripts.story.preview_tsusy import encode, project


def test_mask_equal_earth_wrap_outside_curved_world() -> None:
    from scripts.story.preview_tsusy import pixel_centres

    lon, lat = pixel_centres()
    assert np.isnan(lon[746, 1717]) and np.isnan(lat[746, 1717])
    assert np.isfinite(lon[303, 650]) and np.isfinite(lat[498, 824])


def test_centres_follow_native_axis_order_and_longitude_wrap() -> None:
    lon = np.array([30.0, 390.0, -90.0, np.inf, 30.0])
    lat = np.array([-77.6, -77.6, 0.0, 0.0, 89.0])
    grid = np.full((2700, 1165), np.nan)
    grid[0, 0] = 0
    grid[1800, 582] = 3.019
    assert project(grid, 30.0, lon, lat).tolist() == [0, 0, 31, 255, 255]
    with pytest.raises(ValueError):
        project(grid.T, 30.0, lon, lat)


def test_only_reveal_at_or_after_value_no_missing_cells() -> None:
    values = np.array([0, 0.001, 1, 2.99, 24.9999, -1, np.nan, np.inf, -np.inf])
    assert encode(values).tolist() == [0, 1, 10, 30, 250, 255, 255, 255, 255]
    with pytest.raises(ValueError):
        encode(np.array([26.0]))
