"""Build the atlas's visual-only land fills.

Run from the project root: python -m scripts.story.build_atlas_land

Made with Natural Earth, public domain: https://www.naturalearthdata.com/about/terms-of-use/.
The official 1:50m and 1:110m WGS84 lon/lat archives were retrieved 2026-12-16.
Versions below are from the archives' VERSION.txt (the website lists 4.0.0).
Download the pinned ZIPs to data/raw/natural-earth/ before running. This does not
regenerate the published basemap, contours, point coordinates, or their manifests.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from hashlib import file_digest
from pathlib import Path
from typing import cast
from zipfile import ZipFile

import geopandas as gpd
from pyproj import CRS
from shapely import make_valid, union_all
from shapely.affinity import translate
from shapely.geometry import GeometryCollection, LinearRing, MultiPolygon, Polygon, box
from shapely.geometry.base import BaseGeometry

from analysis.story.atlas import DISPLAY_CRS, PACIFIC_MAX_LONGITUDE, project_line_parts

ROOT = Path(__file__).resolve().parents[2]
SOURCE_CRS = "EPSG:4326"
MAX_SEGMENT_DEGREES = 1.0
SOURCE_WEST = box(-180, -90, PACIFIC_MAX_LONGITUDE, 90)
SOURCE_EAST = box(PACIFIC_MAX_LONGITUDE, -90, 180, 90)


@dataclass(frozen=True)
class LandSource:
    scale: str
    version: str
    sha256: str
    invalid_features: int

    @property
    def name(self) -> str:
        return f"ne_{self.scale}_land"

    @property
    def url(self) -> str:
        return f"https://naturalearth.s3.amazonaws.com/{self.scale}_physical/{self.name}.zip"


SOURCES = (
    LandSource(
        "50m", "4.1.0", "0b8e670cf80dce9cbebe2a193bc44ba5602758c22e1fa603980553646d7ff162", 0
    ),
    # The 110m archive has a self-touching ring in coastal British Columbia.
    LandSource(
        "110m", "4.1.0", "1926c621afd6ac67c3f36639bb1236134a48d82226dc675d3e3df53d02d2a3de", 1
    ),
)


def _polygons(geometry: BaseGeometry) -> Iterator[Polygon]:
    if isinstance(geometry, Polygon) and not geometry.is_empty:
        yield geometry
    elif isinstance(geometry, MultiPolygon):
        for part in geometry.geoms:
            yield from _polygons(part)
    elif isinstance(geometry, GeometryCollection):
        collection = cast("GeometryCollection[BaseGeometry]", geometry)
        for part in collection.geoms:
            yield from _polygons(part)


def _ring_path(ring: LinearRing) -> str:
    # Densify before projecting, especially straight edges added at the 20°E
    # display cut. Equal Earth's outer meridians curve, not straight chords.
    dense = ring.segmentize(MAX_SEGMENT_DEGREES)
    pairs = tuple((float(x), float(y)) for x, y in dense.coords)
    (points,) = project_line_parts((pairs,), DISPLAY_CRS)
    # Same units and sign flip as layers.ts. SVG closes the final segment.
    return "M" + "L".join(f"{round(x)} {round(-y)}" for x, y in points[:-1]) + "Z"


def land_path(features: Iterable[BaseGeometry]) -> str:
    """Clip WGS84 polygon features and produce an even-odd SVG path in atlas metres."""
    shifted: list[Polygon] = []
    for feature in features:
        for polygon in _polygons(feature if feature.is_valid else make_valid(feature)):
            shifted.extend(_polygons(polygon.intersection(SOURCE_WEST)))
            east = polygon.intersection(SOURCE_EAST)
            shifted.extend(_polygons(translate(east, xoff=-360)))

    # Merge internal feature boundaries, including the original antimeridian.
    # Keep the atlas cut itself open between -340° and +20° in lon/lat.
    merged = union_all(shifted).normalize()
    return (
        "\n".join(
            "".join(_ring_path(ring) for ring in (polygon.exterior, *polygon.interiors))
            for polygon in _polygons(merged)
        )
        + "\n"
    )


def _build(source: LandSource) -> None:
    archive = ROOT / "data/raw/natural-earth" / f"{source.name}.zip"
    if not archive.is_file():
        raise FileNotFoundError(f"Download {source.url} to {archive}")
    with archive.open("rb") as raw:
        if file_digest(raw, "sha256").hexdigest() != source.sha256:
            raise ValueError(f"Unexpected archive SHA-256: {archive}")
    with ZipFile(archive) as raw:
        version = raw.read(f"{source.name}.VERSION.txt").decode("ascii").strip()
    if version != source.version:
        raise ValueError(f"Expected {source.version}, got {version}: {archive}")
    frame = gpd.read_file(archive)  # pyright: ignore[reportUnknownMemberType]
    if frame.crs != CRS(SOURCE_CRS):
        raise ValueError(f"Expected {SOURCE_CRS}, got {frame.crs}: {archive}")
    features = cast(list[BaseGeometry], list(frame.geometry))
    if any(not isinstance(feature, (Polygon, MultiPolygon)) for feature in features):
        raise ValueError(f"Expected polygon land features: {archive}")
    invalid = sum(not feature.is_valid for feature in features)
    if invalid != source.invalid_features:
        raise ValueError(f"Unexpected invalid-feature count ({invalid}): {archive}")

    destination = ROOT / "app/src/demos/story" / f"land-{source.scale}.svgpath"
    path = land_path(features)
    if not path.strip():
        raise ValueError(f"No land paths generated: {archive}")
    destination.write_text(path, encoding="utf-8", newline="\n")
    print(
        f"{source.name} {version}: {len(features)} features, {invalid} repaired; {len(path)} bytes"
    )


if __name__ == "__main__":
    for source in SOURCES:
        _build(source)
