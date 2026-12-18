"""Geodesic controls for the published contour geometry diagnostic."""

import pytest

from scripts.story.audit_contour_distance_spread import distance_spread


def test_empirical_quantiles_weight_by_segment_length() -> None:
    # Midpoints are at 1.5 and 3.5 degrees east along the equator.
    # The first segment carries only 1/4 of the length, so p50 is the second.
    p10, p50, p90, count = distance_spread(
        0.0, 0.0, [[[1.0, 0.0], [1.0, 0.0], [2.0, 0.0], [5.0, 0.0]]]
    )
    assert (p10, p50, p90) == pytest.approx((166.979, 389.618, 389.618), abs=0.001)
    assert count == 2


def test_midpoint_across_antimeridian_stays_near_source() -> None:
    p10, p50, p90, count = distance_spread(180.0, 0.0, [[[179.0, 0.0], [-179.0, 0.0]]])
    assert (p10, p50, p90) == pytest.approx((0.0, 0.0, 0.0), abs=1e-6)
    assert count == 1


def test_zero_length_geometry_has_no_quantiles() -> None:
    with pytest.raises(ValueError, match="nonzero"):
        distance_spread(0.0, 0.0, [[[1.0, 1.0], [1.0, 1.0]]])
