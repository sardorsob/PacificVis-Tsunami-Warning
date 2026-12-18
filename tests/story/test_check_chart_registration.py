import math

import pytest
from PIL import Image

from scripts.story.check_chart_registration import (
    fit_axis,
    locate_star,
    mercator_y,
    point_segment_distance,
)


def test_chart_axes_map_longitude_past_the_dateline_and_mercator_latitude() -> None:
    px = fit_axis([(120, 10), (180, 130), (240, 250)])
    py = fit_axis([(mercator_y(-60), 200), (0, 100), (mercator_y(60), 0)])
    assert px(-150 % 360) == pytest.approx(190)
    assert py(mercator_y(30)) == pytest.approx(100 - 100 * math.log(3) / (2 * mercator_y(60)))


def test_distance_uses_segment_interior_and_endpoints() -> None:
    assert point_segment_distance((5, 3), (0, 0), (10, 0)) == pytest.approx(3)
    assert point_segment_distance((14, 3), (0, 0), (10, 0)) == pytest.approx(5)


def test_star_locator_excludes_legend_and_small_gauge_symbol() -> None:
    chart = Image.new("RGB", (900, 943), (15, 20, 75))
    yellow = (250, 230, 50)
    chart.paste(yellow, (80, 110, 100, 120))
    chart.paste(yellow, (300, 250, 304, 254))
    chart.paste(yellow, (495, 192, 515, 202))
    center, count = locate_star(chart)
    assert center == (504.5, 196.5)
    assert count == 200
