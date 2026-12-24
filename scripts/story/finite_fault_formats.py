"""Checks for the exact USGS legacy archive formats used by finite_fault.py."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from math import isfinite

DISP_CELLS = 400
LOCAL_WINDOW_DEG = 15
FSP_COLUMNS = "% LAT LON X==EW Y==NS Z SLIP RAKE TRUP RISE SF_MOMENT"
PARAM_COLUMNS = "#Lat. Lon. depth slip rake strike dip t_rup t_ris t_fal mo"
PARAM_SEGMENT = re.compile(
    r"#Fault_segment\s*=\s*(\d+) nx\(Along-strike\)=\s*(\d+) Dx=\s*([\d.]+)"
    r"km ny\(downdip\)=\s*(\d+) Dy=\s*([\d.]+)km"
)
PARAM_BOUNDARY = re.compile(
    r"#Boundary of Fault_segment\s+(\d+)\. EQ in cell \d+,\d+\. Lon:\s*(\S+)\s+Lat:\s*(\S+)"
)
FSP_LOCATION = re.compile(r"% Loc\s+: LAT = (\S+)\s+LON = (\S+)\s+DEP = (\S+)")


@dataclass(frozen=True)
class DeformationPoint:
    """Native sampling coordinate and three signed displacement components."""

    longitude: float
    latitude: float
    column4_native: float
    column5_native: float
    column6_native: float


@dataclass(frozen=True)
class Inversion:
    """Checked per-segment counts and numeric model rows, unmodified."""

    counts: tuple[int, ...]
    rows: list[tuple[float, ...]]


def tokens(line: str, count: int) -> tuple[float, ...]:
    values = tuple(float(v) for v in line.split())
    if len(values) != count or not all(isfinite(v) for v in values):
        raise ValueError("invalid numeric row (column count or nonfinite value)")
    return values


def lon_offset(lon: float, origin_lon: float) -> float:
    return (lon - origin_lon + 180) % 360 - 180


def check_location(lat: float, lon: float, origin_lat: float, origin_lon: float) -> None:
    if (
        not -90 <= lat <= 90
        or not -360 <= lon <= 360
        or abs(lat - origin_lat) > LOCAL_WINDOW_DEG
        or abs(lon_offset(lon, origin_lon)) > LOCAL_WINDOW_DEG
    ):
        raise ValueError("invalid or nonlocal latitude/longitude")


def parse_deformation(
    payload: bytes, origin_lat: float, origin_lon: float
) -> list[DeformationPoint]:
    """Parse headerless, scattered surface samples without relabeling or snapping."""
    result: list[DeformationPoint] = []
    seen: set[tuple[float, float]] = set()
    for line in payload.decode("ascii").splitlines():
        lon, lat, surface_reference, c4, c5, c6 = tokens(line, 6)
        check_location(lat, lon, origin_lat, origin_lon)
        position = lat, lon_offset(lon, origin_lon)
        if surface_reference != 0 or position in seen:
            raise ValueError("nonzero surface reference or duplicate deformation location")
        seen.add(position)
        result.append(DeformationPoint(lon, lat, c4, c5, c6))
    latitudes = Counter(p.latitude for p in result)
    longitudes = [lon_offset(p.longitude, origin_lon) for p in result]
    if (
        len(result) != DISP_CELLS
        or len(latitudes) != 20
        or set(latitudes.values()) != {20}
        or not min(latitudes) < origin_lat < max(latitudes)
        or not min(longitudes) < 0 < max(longitudes)
        or not any(p.column6_native != 0 for p in result)
    ):
        raise ValueError("unexpected deformation count, coverage or column 6 support")
    return result


def parse_param(payload: bytes, segments: int, lat: float, lon: float) -> Inversion:
    """Check PARAM segment geometry headers and validate every source row."""
    lines = [line.strip() for line in payload.decode("ascii").splitlines() if line.strip()]
    if not lines or not re.fullmatch(
        rf"#Total number of fault_segments=\s*{segments}", lines[0]
    ):
        raise ValueError("PARAM segment count disagrees with archive")
    offset = 1
    counts: list[int] = []
    all_rows: list[tuple[float, ...]] = []
    for segment in range(1, segments + 1):
        block = lines[offset:offset + 9]
        if len(block) != 9:
            raise ValueError("truncated PARAM segment")
        info = PARAM_SEGMENT.fullmatch(block[0])
        bound = PARAM_BOUNDARY.fullmatch(block[1])
        if (
            not info or int(info[1]) != segment or not bound or int(bound[1]) != segment
            or abs(float(bound[3]) - lat) > 1e-4
            or abs(lon_offset(float(bound[2]), lon)) > 1e-4
            or block[2].split() != ["#Lon.", "Lat.", "Depth"]
            or block[8] != PARAM_COLUMNS
        ):
            raise ValueError("invalid PARAM segment identity, boundary or columns")
        nx, ny = int(info[2]), int(info[4])
        count = nx * ny
        if not 0 < count <= len(lines) or min(float(info[3]), float(info[5])) <= 0:
            raise ValueError("invalid PARAM segment size")
        boundary = [tokens(line, 3) for line in block[3:8]]
        if boundary[0] != boundary[-1] or len(set(boundary[:-1])) != 4:
            raise ValueError("malformed PARAM boundary")
        for x, y, depth in boundary:
            check_location(y, x, lat, lon)
            if depth < 0:
                raise ValueError("negative PARAM boundary depth")
        offset += 9
        block_rows = [tokens(line, 11) for line in lines[offset:offset + count]]
        if len(block_rows) != count or len(set(block_rows)) != count:
            raise ValueError("truncated or duplicate PARAM rows")
        for row in block_rows:
            check_location(row[0], row[1], lat, lon)
            if (
                min(row[2], row[3], *row[7:]) < 0
                or abs(row[4]) > 360
                or not 0 <= row[5] <= 360
                or not 0 <= row[6] <= 90
            ):
                raise ValueError("invalid PARAM source value")
        all_rows.extend(block_rows)
        counts.append(count)
        offset += count
    if offset != len(lines):
        raise ValueError("extra PARAM rows")
    return Inversion(tuple(counts), all_rows)


def parse_fsp(payload: bytes, segments: int, lat: float, lon: float, event_code: str) -> Inversion:
    """Check the self-described FSP schema, subfault rows and model identity."""
    lines = [line.strip() for line in payload.decode("ascii").splitlines() if line.strip()]
    text = "\n".join(lines)
    loc = [m for line in lines if (m := FSP_LOCATION.fullmatch(line))]
    if (
        len(loc) != 1
        or abs(float(loc[0][1]) - lat) > 1e-4
        or abs(lon_offset(float(loc[0][2]), lon)) > 1e-4
        or not re.search(rf"^% EventTAG:\s*{re.escape(event_code)}HAYES$", text, re.MULTILINE)
        or not re.search(rf"\bNsg = {segments}\b", text)
        or "% X,Y,Z coordinates in km; SLIP in m" not in lines
        or "% if applicable: RAKE in deg, RISE in s, TRUP in s, slip in each TW in m" not in lines
    ):
        raise ValueError("FSP model identity or documented units mismatch")
    counts: list[int] = []
    block_count, expected = 0, 0
    in_rows = False
    all_rows: list[tuple[float, ...]] = []
    for line in lines:
        count = re.fullmatch(r"% Nsbfs = (\d+) subfaults", line)
        if count:
            if block_count != expected:
                raise ValueError("FSP segment row count mismatch")
            expected = int(count[1])
            block_count = 0
            in_rows = False
            counts.append(expected)
        elif line == FSP_COLUMNS:
            if not expected or in_rows:
                raise ValueError("unexpected FSP row header")
            in_rows = True
        elif not line.startswith("%"):
            if not in_rows or block_count >= expected:
                raise ValueError("FSP row outside declared segment")
            row = tokens(line, 10)
            check_location(row[0], row[1], lat, lon)
            if min(row[4], row[5], *row[7:]) < 0 or abs(row[6]) > 360:
                raise ValueError("invalid FSP source value")
            all_rows.append(row)
            block_count += 1
    if len(counts) != segments or block_count != expected or len(set(all_rows)) != len(all_rows):
        raise ValueError("FSP segment or unique row count mismatch")
    return Inversion(tuple(counts), all_rows)


def compare_inversions(param: Inversion, fsp: Inversion) -> dict[str, float | int]:
    """Cross-check slip and rake; audit but do not harmonize geometry, clocks or moment."""
    if param.counts != fsp.counts:
        raise ValueError("PARAM/FSP segment sizes disagree")
    max_location_delta = 0.0
    max_rupture_delta = 0.0
    moment_differences = 0
    for basic, complete in zip(param.rows, fsp.rows, strict=True):
        if (
            abs(basic[3] / 100 - complete[5]) > 5.1e-5
            or abs(basic[4] - complete[6]) > 1e-4
        ):
            raise ValueError("PARAM/FSP slip scale or rake disagreement")
        max_location_delta = max(
            max_location_delta, abs(basic[0] - complete[0]),
            abs(lon_offset(basic[1], complete[1])),
        )
        max_rupture_delta = max(max_rupture_delta, abs(basic[7] - complete[7]))
        # PARAM moment is consistent with dyne cm on total moment. Comparison
        # is diagnostic only; neither file becomes a substitute for the other.
        param_moment_nm = basic[-1] / 1e7
        fsp_moment_nm = complete[-1]
        if abs(param_moment_nm - fsp_moment_nm) > 0.01 * max(param_moment_nm, fsp_moment_nm):
            moment_differences += 1
    return {
        "max_lat_or_lon_difference_deg": round(max_location_delta, 8),
        "max_rupture_time_difference_s": round(max_rupture_delta, 8),
        "subfault_moments_differ_over_1_percent": moment_differences,
    }
