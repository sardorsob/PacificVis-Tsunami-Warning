import numpy as np
from pyproj import Transformer

from analysis.story.atlas import DISPLAY_CRS
from analysis.story.bathymetry import BathymetryGrid
from scripts.story.build_atlas_relief import (
    X_LIMIT,
    Y_LIMIT,
    geographic_shade,
    project_shade,
    sample_land,
)


def test_shading_faces_northwest_and_masks_ocean_and_nodata() -> None:
    lon = np.arange(-179.5, 180)
    lat = np.arange(-89.5, 90)
    # Equal elevations at the two sample cells, opposite slopes on either side.
    elevation = np.full((len(lat), len(lon)), -100.0)
    elevation[89:92, 177:184] = (3000, 2000, 1000, 0, 1000, 2000, 3000)
    elevation[89, 180] = np.nan
    alpha = geographic_shade(BathymetryGrid(lon, lat, elevation))
    assert alpha[90, 179] > alpha[90, 181] > 0
    assert alpha[90, 176] == alpha[89, 180] == 0


def test_sample_wraps_longitude_and_respects_nearest_water_cell() -> None:
    shade = np.full((4, 8), 20, dtype=np.uint8)
    shade[:, -1] = 60
    shade[:, 4] = 0
    sampled = sample_land(shade, np.array([-180.01, 179.99, -179.99, 1.0]), np.zeros(4))
    assert sampled.tolist() == [40, 40, 40, 0]


def test_projection_is_north_first_and_does_not_wrap_outside_world() -> None:
    shade = np.full((90, 180), 10, dtype=np.uint8)
    shade[45:] = 80
    pixel = 100_000
    alpha = project_shade(shade, pixel)
    assert alpha.shape == (170, 346)
    project = Transformer.from_crs(4326, DISPLAY_CRS, always_xy=True)
    for lon, lat, value in ((139.7, 38.0, 80), (-70.7, -33.0, 10), (179.0, 2.0, 80)):
        x, y = project.transform(lon, lat)
        assert alpha[int((Y_LIMIT - y) / pixel), int((X_LIMIT + x) / pixel)] == value
    assert alpha[0, :].max() == 0
    assert alpha[30, 0] == alpha[30, -1] == 0
