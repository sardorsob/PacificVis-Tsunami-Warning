"""Offline test of axis registration and selected labelled pixels on archived charts."""

import argparse
import csv
import io
import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from itertools import pairwise
from pathlib import Path
from typing import TypedDict

from PIL import Image

from scripts.story.audit_replay_coverage import verify_bytes

Point = tuple[float, float]
Row = dict[str, str | float]
LONGITUDES = (120, 150, 180, 210, 240, 270, 300)
LATITUDES = (-60, -30, 0, 30, 60)


@dataclass(frozen=True)
class Chart:
    name: str
    path: str
    digest: str
    lon_ticks: tuple[float, ...]
    lat_ticks: tuple[float, ...]
    chart_lon_lat: Point
    catalog_lon_lat: Point
    printed_origin: str
    catalog_origin: str


# Two visually measured templates; lon ticks run left to right and lat ticks south to north.
WIDE_LON = (127, 252, 376.5, 501, 625.5, 750.5, 875)
NARROW_LON = (126.5, 251, 375, 499, 623, 747.5, 871.5)
WIDE_LAT = (795, 613.5, 483.5, 353.5, 171)
NARROW_LAT = (793.5, 612.5, 483, 353.5, 172)
CHARTS = (
    Chart(
        "Chiniak", "contour-audit-v1/us2000cmy3.jpg",
        "e4803fa27fbba850602893aae074db1be21e4dac06acafe60e40fcf8b6fbc3d0",
        WIDE_LON, WIDE_LAT, (-149.10, 56), (-149.1658, 56.0039),
        "2018-01-23T09:31:41Z", "2018-01-23T09:31:40.890Z",
    ),
    Chart(
        "Sulangan", "contour-audit-v1/usp000jr83.jpg",
        "5fbdb074d5c361cc0fe7210028cdcd19a898484905a5caacf46ca021235ffdfc",
        NARROW_LON, NARROW_LAT, (127.10, 10.90), (126.638, 10.811),
        "2012-08-31T12:47:36Z", "2012-08-31T12:47:33.380Z",
    ),
    Chart(
        "Haida Gwaii", "contour-audit-v1/usp000juhz.jpg",
        "3944110c2f016caa15541d4c9c5741181b9b3e8c5f769ecdfdbd68e02b5d2dad",
        (127, 252, 376.5, 501, 626, 750.5, 875.5),
        (795.5, 614, 483.5, 353.5, 171.5),
        (-131.90, 52.90), (-132.101, 52.788),
        "2012-10-28T03:04:10Z", "2012-10-28T03:04:08.820Z",
    ),
    Chart(
        "Illapel", "chart-registration-v1/us20003k7a.jpg",
        "b0d32edb287c488b2be22bde78c09cb40943b025a51aefc5830910a9b20187bd",
        WIDE_LON, WIDE_LAT, (-71.75, -31.58), (-71.6744, -31.5729),
        "2015-09-16T22:54:31Z", "2015-09-16T22:54:32.860Z",
    ),
    Chart(
        "Tōhoku", "chart-registration-v1/tohoku.jpg",
        "37dd7d35a23a8e8e16e8ba75a581a4a707c5c1e531480ae9dd1de7e884c37e52",
        NARROW_LON, NARROW_LAT, (142.369, 38.322), (142.373, 38.297),
        "2011-03-11T05:46:23Z", "2011-03-11T05:46:24.120Z",
    ),
)

# Picks on bold white curves followed visually from printed hour labels, not fit to native lines.
CONTROLS = {
    "Illapel": (
        "contours-v1/us20003k7a.geojson.json",
        "fa5480ee1f00beced4f51ab44a696e1d2a5e7d5d5365411d0888a6ae7c9db7f0",
        {3: (750, 690), 6: (670, 548.5), 9: (520, 676), 12: (430, 603), 18: (320, 456)},
    ),
    "Tōhoku": (
        "ttt_contours_2011_tohoku_layer17.geojson",
        "77a64b82a18ef424b2720ffe08d551ff743433547ede3b2e23e478fc7d887b28",
        {3: (235, 429), 6: (398, 415), 9: (477, 463), 12: (577, 477), 18: (700, 581.5)},
    ),
}


def mercator_y(latitude: float) -> float:
    return math.asinh(math.tan(math.radians(latitude)))


def fit_axis(points: Sequence[Point]) -> Callable[[float], float]:
    """Unweighted affine fit on calibration ticks only."""
    mean_x = sum(x for x, _ in points) / len(points)
    mean_y = sum(y for _, y in points) / len(points)
    slope = sum((x - mean_x) * (y - mean_y) for x, y in points) / sum(
        (x - mean_x) ** 2 for x, _ in points
    )
    return lambda x: mean_y + slope * (x - mean_x)


def point_segment_distance(p: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    squared = dx * dx + dy * dy
    f = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / squared)) if squared else 0
    return math.hypot(p[0] - a[0] - f * dx, p[1] - a[1] - f * dy)


def great_circle_km(a: Point, b: Point) -> float:
    lon1, lat1 = map(math.radians, a)
    lon2, lat2 = map(math.radians, b)
    h = math.sin((lat2 - lat1) / 2) ** 2 + (
        math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 6371 * 2 * math.asin(min(1, math.sqrt(h)))


def locate_star(chart: Image.Image) -> tuple[Point, int]:
    """Locate the sole large connected yellow component inside the map, without using its origin."""
    if chart.width != 900 or chart.height < 830:
        raise ValueError("unexpected chart dimensions")
    rgb = chart.convert("RGB").tobytes()
    yellow: set[tuple[int, int]] = set()
    for y in range(74, 820):
        for x in range(66, 872):
            if x <= 210 and y <= 220:  # exclude the inset legend and its border
                continue
            i = 3 * (y * chart.width + x)
            if rgb[i] > 200 and rgb[i + 1] > 195 and rgb[i + 2] < 170:
                yellow.add((x, y))
    candidates: list[list[tuple[int, int]]] = []
    while yellow:
        pending = [yellow.pop()]
        component: list[tuple[int, int]] = []
        while pending:
            x, y = pending.pop()
            component.append((x, y))
            for neighbor in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if neighbor in yellow:
                    pending.append(neighbor)
                    yellow.remove(neighbor)
        if len(component) > 60:
            candidates.append(component)
    if len(candidates) != 1:
        raise ValueError(f"expected one large yellow earthquake symbol, got {len(candidates)}")
    component = candidates[0]
    n = len(component)
    return (sum(x for x, _ in component) / n, sum(y for _, y in component) / n), n


def bright_pixel_distance(chart: Image.Image, point: Point) -> float:
    """Validate picked stroke pixels, without trying to assign their labels by color."""
    rgb = chart.convert("RGB").tobytes()
    x, y = point
    distances: list[float] = []
    for py in range(round(y) - 1, round(y) + 2):
        for px in range(round(x) - 1, round(x) + 2):
            i = 3 * (py * chart.width + px)
            colors = rgb[i:i + 3]
            if min(colors) > 200 and max(colors) - min(colors) < 28:
                distances.append(math.dist((px, py), point))
    return min(distances)


class Geometry(TypedDict):
    type: str
    coordinates: list[list[Point]]


class Feature(TypedDict):
    properties: dict[str, float]
    geometry: Geometry


def native_distances(
    features: list[Feature], picks: Mapping[int, Point], x: Callable[[float], float],
    y: Callable[[float], float],
) -> dict[int, float]:
    results: dict[int, float] = {}
    for h, p in picks.items():
        distances: list[float] = []
        for f in features:
            if f["properties"]["HOURS"] != h:
                continue
            geometry = f["geometry"]
            if geometry["type"] != "MultiLineString":
                raise ValueError(f"expected MultiLineString at hour {h}")
            for line in geometry["coordinates"]:
                points = [(lon % 360, lat) for lon, lat in line]
                for (lon1, lat1), (lon2, lat2) in pairwise(points):
                    # The chart does not contain Greenwich. Do not join across that seam.
                    if abs(lon2 - lon1) < 180:
                        a = (x(lon1), y(mercator_y(lat1)))
                        b = (x(lon2), y(mercator_y(lat2)))
                        distances.append(point_segment_distance(p, a, b))
        results[h] = min(distances)
    return results


def write_csv(path: Path, rows: list[Row]) -> None:
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run(image_root: Path, native_root: Path, output: Path) -> None:
    registration: list[Row] = []
    comparisons: list[Row] = []
    for c in CHARTS:
        data = verify_bytes(image_root / c.path, c.digest)
        with Image.open(io.BytesIO(data)) as original:
            chart = original.convert("RGB")
        star, star_pixels = locate_star(chart)
        lon = list(zip(LONGITUDES, c.lon_ticks, strict=True))
        lat = list(zip(LATITUDES, c.lat_ticks, strict=True))
        x = fit_axis(lon[::2])
        y = fit_axis([(mercator_y(deg), px) for deg, px in lat[::2]])
        linear_y = fit_axis(lat[::2])
        predicted = (x(c.chart_lon_lat[0] % 360), y(mercator_y(c.chart_lon_lat[1])))
        registration.append({
            "chart": c.name, "image_path": c.path, "image_sha256": c.digest,
            "held_lon_max_abs_px": max(abs(x(deg) - px) for deg, px in lon[1::2]),
            "held_merc_lat_max_abs_px": max(abs(y(mercator_y(deg)) - px) for deg, px in lat[1::2]),
            "held_linear_lat_max_abs_px": max(abs(linear_y(deg) - px) for deg, px in lat[1::2]),
            "star_x_px": star[0], "star_y_px": star[1], "star_yellow_pixels": star_pixels,
            "printed_lon_deg": c.chart_lon_lat[0], "printed_lat_deg": c.chart_lon_lat[1],
            "catalog_lon_deg": c.catalog_lon_lat[0], "catalog_lat_deg": c.catalog_lon_lat[1],
            "printed_origin_utc": c.printed_origin, "catalog_origin_utc": c.catalog_origin,
            "chart_minus_catalog_seconds": (
                datetime.fromisoformat(c.printed_origin) - datetime.fromisoformat(c.catalog_origin)
            ).total_seconds(),
            "printed_star_residual_px": math.dist(predicted, star),
            "printed_vs_catalog_location_km": great_circle_km(c.chart_lon_lat, c.catalog_lon_lat),
        })
        if c.name in CONTROLS:
            path, digest, picks = CONTROLS[c.name]
            native = verify_bytes(native_root / path, digest)
            features: list[Feature] = json.loads(native)["features"]
            distances = native_distances(features, picks, x, y)
            comparisons.extend({
                "chart": c.name, "native_path": path, "native_sha256": digest,
                "printed_hours": h, "image_x_px": p[0], "image_y_px": p[1],
                "nearest_bright_pixel_px": bright_pixel_distance(chart, p),
                "nearest_same_hour_native_px": distances[h],
            } for h, p in picks.items())
    output.mkdir(parents=True, exist_ok=True)
    write_csv(output / "registration.csv", registration)
    write_csv(output / "control-picks.csv", comparisons)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image-root", type=Path, required=True)
    parser.add_argument("--native-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.image_root, args.native_root, args.output)


if __name__ == "__main__":
    main()
