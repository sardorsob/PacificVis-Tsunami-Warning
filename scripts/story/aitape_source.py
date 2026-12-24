"""Reproduce the 1998 Aitape timing and resolution audit, without modeling a wave."""

import argparse
import json
from datetime import UTC, datetime, timedelta
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

from analysis.story.bathymetry import EARTH_RADIUS_M

MAINSHOCK = datetime.fromisoformat("1998-07-17T08:49:13.280+00:00")
MARKER = datetime(1998, 7, 17, 9, 2, tzinfo=UTC)
EARTHQUAKE_LON_LAT = (141.926, -2.961)
SLUMP_LON_LAT = (142.2582, -2.8791)
WIDTH_KM, LENGTH_KM = 4.2, 4.5
TRAVEL_KM = 0.980
MOTION_S, CHARACTERISTIC_S, MARKER_ERROR_S = 100, 32, 45
FRAME_S = 600
PDF = "https://nhess.copernicus.org/articles/8/243/2008/nhess-8-243-2008.pdf"
DAVIES = "https://nctr.pmel.noaa.gov/PNG/Upng/Davies020411/"


def frame_bracket(elapsed_s: float, frame_s: int = FRAME_S) -> tuple[int, int]:
    """Return adjacent sampled frames, in seconds, that bracket an elapsed time."""
    if elapsed_s < 0 or frame_s <= 0:
        raise ValueError("Expected nonnegative elapsed time and a positive frame interval")
    previous = int(elapsed_s // frame_s) * frame_s
    return previous, previous if elapsed_s == previous else previous + frame_s


def clock_record(instant: datetime) -> dict[str, object]:
    """Describe a UTC scenario time relative to the retained earthquake clock."""
    if instant.utcoffset() != timedelta(0):
        raise ValueError("Expected a UTC timestamp")
    elapsed = (instant - MAINSHOCK).total_seconds()
    return {
        "utc": instant.isoformat(timespec="milliseconds"),
        "mainshock_elapsed_s": elapsed,
        "frame_bracket_elapsed_s": frame_bracket(elapsed),
    }


def sphere_distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Compute the great-circle distance between geographic (lon, lat) pairs."""
    lon1, lat1 = map(radians, a)
    lon2, lat2 = map(radians, b)
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return EARTH_RADIUS_M / 1000 * 2 * asin(sqrt(min(1.0, h)))


def span_at_grid(arcmin: int) -> dict[str, object]:
    """Compare physical dimensions with local geographic-grid spacings, not cell counts."""
    if arcmin <= 0:
        raise ValueError("Positive grid spacing required")
    lat_km = EARTH_RADIUS_M / 1000 * radians(arcmin / 60)
    lon_km = lat_km * cos(radians(SLUMP_LON_LAT[1]))
    return {
        "cell_ns_km": lat_km,
        "cell_ew_km": lon_km,
        "width_in_local_cell_spacings": [WIDTH_KM / lat_km, WIDTH_KM / lon_km],
        "length_in_local_cell_spacings": [LENGTH_KM / lat_km, LENGTH_KM / lon_km],
        "travel_in_local_cell_spacings": [TRAVEL_KM / lat_km, TRAVEL_KM / lon_km],
    }


def audit() -> dict[str, object]:
    """Build a clock-only scenario and geometric resolution receipt from cited inputs."""
    onset = MARKER - timedelta(seconds=MOTION_S / 2)
    end = onset + timedelta(seconds=MOTION_S)
    ready = onset + timedelta(seconds=CHARACTERISTIC_S)
    witness_coast = [datetime(1998, 7, 17, 9, m, tzinfo=UTC) for m in (0, 8)]
    witness_jetty = [datetime(1998, 7, 17, 9, m, tzinfo=UTC) for m in (14, 15)]
    return {
        "event_id": "usp0008rpa",
        "separate_event_id_not_used": "usp000bbpf",
        "status": "hold_physical_wave",
        "earthquake": {
            "origin": clock_record(MAINSHOCK),
            "epicentre_lon_lat_deg": EARTHQUAKE_LON_LAT,
            "source": "USGS ComCat and frozen atlas catalog",
        },
        "slump": {
            "source": f"{PDF}#page=5 (p. 247, §§4–5); #page=13 (p. 255, §6.4.1)",
            "centroid_lon_lat_deg": SLUMP_LON_LAT,
            "catalog_epicentre_to_centroid_km": sphere_distance_km(
                EARTHQUAKE_LON_LAT, SLUMP_LON_LAT
            ),
            "width_km": WIDTH_KM,
            "length_km": LENGTH_KM,
            "thickness_m": 750,
            "volume_km3": 6.4,
            "initial_midpoint_water_depth_m": 1420,
            "displacement_km": TRAVEL_KM,
            "displacement_azimuth_deg": 349,
            "initial_acceleration_m_s2": 0.47,
            "model_peak_speed_m_s": 15,
            "characteristic_s": CHARACTERISTIC_S,
            "duration_s": MOTION_S,
        },
        "grid_resolution": {
            "2_arcmin": span_at_grid(2),
            "6_arcmin": span_at_grid(6),
        },
        "clock_scenario_not_observed": {
            "assumption": "Use nominal 09:02:00 UTC as midpoint of a 100 s motion.",
            "marker": clock_record(MARKER),
            "marker_timing_sensitivity_s": MARKER_ERROR_S,
            "inferred_onset": clock_record(onset),
            "inferred_onset_sensitivity": [
                clock_record(onset + timedelta(seconds=sign * MARKER_ERROR_S)) for sign in (-1, 1)
            ],
            "model_initial_condition_time": clock_record(ready),
            "inferred_end": clock_record(end),
            "frame_interval_s": FRAME_S,
            "motion_duration_in_frame_intervals": MOTION_S / FRAME_S,
            "characteristic_time_in_frame_intervals": CHARACTERISTIC_S / FRAME_S,
        },
        "witness_interpretations_not_source_times": {
            "source": f"{DAVIES} abstract and §4.4",
            "affected_coast_approximate": [clock_record(t) for t in witness_coast],
            "aitape_jetty_approximate": [clock_record(t) for t in witness_jetty],
        },
    }


def main() -> None:
    """Print JSON or save a fresh receipt to the given path."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    rendered = json.dumps(audit(), indent=2, sort_keys=True, allow_nan=False) + "\n"
    if args.out is None:
        print(rendered, end="")
    else:
        with args.out.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(rendered)


if __name__ == "__main__":
    main()
