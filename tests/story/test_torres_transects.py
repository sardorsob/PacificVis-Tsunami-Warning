import numpy as np
import pytest

from analysis.story.bathymetry import BathymetryGrid
from scripts.story.torres_transects import feature_crossings, model_samples, transect_pixels


def test_crossings_keep_native_parts_and_deduplicate_shared_vertex() -> None:
    parts = [
        [(141.0, -9.0), (142.0, -10.0), (143.0, -9.0), (143.0, -11.0)],
        [(140.5, -9.0), (140.75, -9.0)],
        [(143.5, -11.0), (144.0, -10.0)],
        [(170.0, -9.0), (-170.0, -11.0)],
        [(179.0, -9.9), (-179.0, -10.87)],  # False crossing near 142° if seam isn't guarded.
    ]
    hits = feature_crossings(parts, -10.0)
    assert [(h.longitude, h.part, h.segment) for h in hits] == [
        (142.0, 0, 0),
        (143.0, 0, 2),
        (144.0, 2, 0),
    ]


def test_collinear_overlap_is_not_a_single_crossing() -> None:
    with pytest.raises(ValueError, match="collinear overlap"):
        feature_crossings([[(139.0, -10.0), (140.5, -10.0)]], -10.0)


def test_grid_edges_select_north_east_and_also_sample_adjacent_south() -> None:
    grid = BathymetryGrid(
        lon=np.array([139.75, 140.25, 140.75]),
        lat=np.array([-10.25, -9.75, -9.25]),
        elevation_m=np.zeros((3, 3)),
    )
    assert transect_pixels(grid, 140.0, -10.0) == ([(1, 1), (0, 1)], True, True)


def test_edge_samples_preserve_signed_difference_and_unreachable_state() -> None:
    grid = BathymetryGrid(
        lon=np.array([139.75, 140.25, 140.75]),
        lat=np.array([-10.25, -9.75, -9.25]),
        elevation_m=np.full((3, 3), -30.0),
    )
    travel = np.full((3, 3), np.inf)
    travel[1, 1] = 3900.0
    north, south = model_samples(
        {"crossing_lon_deg": 140.0, "transect_lat_deg": -10.0, "contour_label_hours": 1},
        grid,
        travel,
    )
    assert (north["model_minus_label_min"], north["pixel_depth_m"]) == (5.0, 30.0)
    assert (south["sample_state"], south["model_minus_label_min"]) == ("unreachable", None)
