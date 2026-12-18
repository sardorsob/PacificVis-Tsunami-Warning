import numpy as np

from analysis.story.bathymetry import BathymetryGrid
from scripts.story.audit_torres_strait import (
    audit_extent,
    bottleneck_depth_m,
    containing_pixel,
    grid_provenance,
)


def test_containing_pixel_chooses_north_east_pixel_on_internal_boundary() -> None:
    grid = BathymetryGrid(
        lon=np.array([140.0 + 0.5 / 60, 140.0 + 1.5 / 60, 140.0 + 2.5 / 60]),
        lat=np.array([-11.0 + 0.5 / 60, -11.0 + 1.5 / 60, -11.0 + 2.5 / 60]),
        elevation_m=np.ones((3, 3)),
    )
    assert containing_pixel(grid, 140.0 + 1 / 60, -11.0 + 1 / 60, 1) == (1, 1)


def test_bottleneck_uses_deeper_detour_but_not_diagonal_corners() -> None:
    assert (
        bottleneck_depth_m(np.array([[-15.0, -3.0, -15.0], [-12.0, -9.0, -10.0]]), (0, 0), (0, 2))
        == 9.0
    )
    assert bottleneck_depth_m(np.array([[-12.0, 0.0], [np.nan, -12.0]]), (0, 0), (1, 1)) is None


def test_regional_audit_does_not_relocate_land_endpoint_or_wrap_around_barrier() -> None:
    lon = 140 + (np.arange(24) + 0.5) / 6
    lat = -11 + (np.arange(12) + 0.5) / 6
    elevation = np.full((12, 24), -20.0)
    bounds = (140, 144, -11, -9)
    grid = BathymetryGrid(lon, lat, elevation)
    dry_at = containing_pixel(grid, 140.25, -10.25, 10)
    elevation[dry_at] = 5
    land = audit_extent(grid, 10, "narrow", bounds)
    assert (land["west_wet"], land["east_wet"], land["d8_hours"]) == (False, True, None)
    elevation[dry_at] = -20
    elevation[:, 10] = 0
    barred = audit_extent(grid, 10, "narrow", bounds)
    assert (barred["four_connected"], barred["d8_hours"], barred["fmm_hours"]) == (
        False,
        None,
        None,
    )
    assert barred["d8_state"] == barred["fmm_state"] == "disconnected"


def test_grid_provenance_uses_three_distinct_pinned_registrations() -> None:
    expected = {
        1: (
            "S30E120.earth_gebco_01m_p.jp2",
            "cb4d2e454260c675b861d62fe2a4b108af10b8014bc9bbfe648831a7b0abe6ed",
        ),
        6: (
            "earth_gebco_06m_p.grd",
            "88045b5a43f8306230bfefe366c8728ee3253185d820168b1973e6af2995f4f2",
        ),
        10: (
            "earth_gebco_10m_p.grd",
            "904cfa2d3571b6225262bc0b698eb2cb5ee3004dbb51fc3c421f9aa082143158",
        ),
    }
    for resolution, names_and_hashes in expected.items():
        path, digest = grid_provenance(resolution)
        assert (path.name, digest) == names_and_hashes
