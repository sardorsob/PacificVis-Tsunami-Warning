import numpy as np
import pytest

from scripts.story.check_tsusy_pixels import land_footprints, reconcile_zeros


def test_land_pixel_footprints_use_evenodd_and_do_not_assert_browser_rendering() -> None:
    outer = "M0 0L60000 0L60000 20000L0 20000Z"
    holes = "M20000 0L30000 0L30000 20000L20000 20000ZM40000 0L60000 0L60000 20000L40000 20000Z"
    assert land_footprints(outer + holes, [(425, 860), (425, 861), (425, 862)]) == [
        "covered",
        "partial",
        "clear",
    ]


def test_reconciliation_keeps_zero_pixels_distinct_from_unique_native_cells() -> None:
    field = np.full((4, 3), np.nan)
    field[0, 0] = 0
    field[2, 2] = 0
    field[3, 2] = 1
    pixels = np.array([[0, 0, 255], [10, 255, 255]], dtype=np.uint8)
    # Two pixels select the same isolated zero; no pixel selects the other zero.
    iy = np.array([[0, 0, 0], [2, 1, 1]])
    ix = np.array([[0, 0, 1], [3, 1, 2]])
    out = reconcile_zeros(field, ix, iy, pixels)
    assert out == (2, 1, [(0, 0, 0, 0, True), (0, 1, 0, 0, True)])
    pixels[0, 0] = 255
    with pytest.raises(ValueError, match="mismatch"):
        reconcile_zeros(field, ix, iy, pixels)
