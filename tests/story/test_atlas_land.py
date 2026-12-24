"""The land plate must agree with the atlas's metres and fill only real land."""

from pathlib import Path

import pytest
from pyproj import Transformer
from shapely.geometry import Point, Polygon, box

from analysis.story.atlas import DISPLAY_CRS

ROOT = Path(__file__).resolve().parents[2]
TO_DISPLAY = Transformer.from_crs(4326, DISPLAY_CRS, always_xy=True)


def _rings(path: str) -> list[Polygon]:
    return [
        Polygon([tuple(map(int, p.split())) for p in ring[:-1].split("L")])
        for ring in "".join(path.splitlines())[1:].split("M")
    ]


def _filled(rings: list[Polygon], lon: float, lat: float) -> bool:
    x, y = TO_DISPLAY.transform(lon, lat)
    point = Point(x, -y)
    return sum(ring.contains(point) for ring in rings) % 2 == 1


def test_seam_crossing_polygon_stays_on_two_edges() -> None:
    from scripts.story.build_atlas_land import land_path

    rings = _rings(land_path([box(12, 15, 30, 65)]))
    assert len(rings) == 2
    assert all(ring.is_valid and ring.bounds[0] * ring.bounds[2] > 0 for ring in rings)
    assert _filled(rings, 19.9, 35)
    assert _filled(rings, 20.1, 35)
    assert not _filled(rings, -160, 35)


def test_polygon_hole_stays_water() -> None:
    from scripts.story.build_atlas_land import land_path

    shape = Polygon(
        box(-160, 30, -150, 40).exterior.coords,
        [
            box(-157, 32, -153, 38).exterior.coords,
        ],
    )
    rings = _rings(land_path([shape]))
    assert _filled(rings, -159, 35)
    assert not _filled(rings, -155, 35)


def test_open_borders_never_draw_a_chord_across_the_display_cut() -> None:
    from scripts.story.build_atlas_borders import border_path

    path = border_path((((19.0, 10.0), (21.0, 10.0)),))
    assert "Z" not in path
    parts = path.strip().split("M")[1:]
    assert len(parts) == 2
    for part in parts:
        xs = [int(point.split()[0]) for point in part.split("L")]
        assert max(xs) - min(xs) < 120_000


@pytest.mark.parametrize("scale", ["50m", "110m"])
def test_shipped_land_occupancy(scale: str) -> None:
    asset = ROOT / "app/src/demos/story" / f"land-{scale}.svgpath"
    assert asset.is_file(), f"Atlas land asset unavailable: {asset}"
    rings = _rings(asset.read_text(encoding="utf-8"))
    for lon, lat in [(-151, 64), (100, 51), (-113, 40), (-65, -12), (147, -35), (138, 36)]:
        assert _filled(rings, lon, lat), (lon, lat)
    for lon, lat in [(-150, 30), (-160, 40), (177, 31), (-90, -25), (151, -45)]:
        assert not _filled(rings, lon, lat), (lon, lat)
    if scale == "50m":
        assert _filled(rings, -155.5, 19.6)  # Hawaiʻi Island interior.
