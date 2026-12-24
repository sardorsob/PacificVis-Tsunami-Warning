"""Generalized context only, not a statement of sovereignty or historical borders.

Run python -m scripts.story.build_atlas_borders PATH_TO_ZIP.
Natural Earth 1:50m, v5.1.0, public domain; retrieved 2026-12-24:
https://naturalearth.s3.amazonaws.com/50m_cultural/ne_50m_admin_0_boundary_lines_land.zip
"""

import argparse
from hashlib import file_digest
from pathlib import Path
from typing import cast

import geopandas as gpd
from pyproj import CRS
from shapely.geometry import LineString
from shapely.geometry.base import BaseGeometry

from analysis.story.atlas import DISPLAY_CRS, Coordinate, project_line_parts, split_at_display_seam

SHA256 = "02f369ae10578c4ce33fc4a08f8cdd69ea11eb39b44d7923e88eb7199aaff8ea"
DEST = Path(__file__).resolve().parents[2] / "app/src/demos/story/borders-50m.svgpath"


def border_path(lines: tuple[tuple[Coordinate, ...], ...]) -> str:
    """Keep line ends open at the Pacific projection cut; SVG y is south-positive."""
    parts = tuple(part for line in lines for part in split_at_display_seam(line))
    return "\n".join(
        "M" + "L".join(f"{round(x)} {round(-y)}" for x, y in part)
        for part in project_line_parts(parts, DISPLAY_CRS)
    )


def build(archive: Path) -> None:
    """Export only Natural Earth's international class, omitting disputed/uncertain lines."""
    with archive.open("rb") as source:
        if file_digest(source, "sha256").hexdigest() != SHA256:
            raise ValueError("Unexpected Natural Earth boundary archive")
    frame = gpd.read_file(archive)  # pyright: ignore[reportUnknownMemberType]
    if frame.crs != CRS("EPSG:4326") or len(frame) != 390:
        raise ValueError("Unexpected boundary CRS or feature count")
    selected = cast(
        gpd.GeoDataFrame, frame[frame["FEATURECLA"] == "International boundary (verify)"]
    )
    lines = cast(list[BaseGeometry], list(selected.geometry.explode()))
    if len(selected) != 355 or len(lines) != 358:
        raise ValueError("Unexpected international feature or part count")
    coordinates: list[tuple[Coordinate, ...]] = []
    for line in lines:
        if not isinstance(line, LineString) or not line.is_valid or line.is_empty:
            raise ValueError("Unexpected international line geometry")
        coordinates.append(tuple((float(x), float(y)) for x, y in line.coords))
    DEST.write_text(border_path(tuple(coordinates)) + "\n", encoding="utf-8")
    print(f"{len(lines)} parts from {len(selected)} international features; 35 others omitted")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    build(parser.parse_args().archive)
