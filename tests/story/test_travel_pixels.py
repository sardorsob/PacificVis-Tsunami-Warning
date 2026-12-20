import numpy as np

from scripts.story.travel_pixels import encode


def test_travel_bounds_never_round_early_or_extrapolate() -> None:
    a = np.array([0.0, 601.0, 7200.0, 7201.0, np.inf, 108001.0, 0.0])
    b = np.array([0.0, 600.0, 3600.0, 3600.0, 300.0, 108000.0, 1.0])
    mask = np.array([False] * 6 + [True])
    pixels, stats = encode(a, b, mask)
    assert pixels.tolist() == [
        [0, 0, 0],
        [1, 2, 0],
        [6, 12, 0],
        [255, 255, 0],
        [255, 255, 0],
        [180, 181, 0],
        [255, 255, 0],
    ]
    assert stats["common"] == 6
    assert stats["open_water"] == 5
    assert stats["shown_60m"] == 4
    assert stats["shown_30m"] == 3
    assert stats["shown_120m"] == 5
    np.testing.assert_array_equal(encode(b, a, mask)[0], pixels)
