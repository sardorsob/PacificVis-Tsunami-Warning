"""Transform the frozen 2019–2026 NCEI inventories without inferring observation times."""

from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any

from pyproj import Geod

from scripts.build_ncei_observations import (
    _component_state,  # pyright: ignore[reportPrivateUsage]
    _coordinates,  # pyright: ignore[reportPrivateUsage]
    _travel,  # pyright: ignore[reportPrivateUsage]
)

type Row = dict[str, Any]
GEOD = Geod(ellps="WGS84")
KAMCHATKA = "us6000qw60"
STATION_SCHEMA = "kamchatka-2025"
CLOCK = ("Day", "Hour", "Min")


def _clock(item: Row, prefix: str) -> Row:
    keys = tuple(prefix + part for part in CLOCK)
    state = _component_state(item, keys, (31, 23, 59))
    for key, lower, upper in zip(keys, (1, 0, 0), (31, 23, 59), strict=True):
        value = item.get(key)
        if value is not None and (type(value) is not int or not lower <= value <= upper):
            raise ValueError("Invalid NCEI clock components")
    return {
        "state": state,
        "day": item.get(keys[0]),
        "hour": item.get(keys[1]),
        "minute": item.get(keys[2]),
    }


def report(event: Row, item: Row, source: str, digest: str) -> tuple[Row, Row | None]:
    """Keep partial fields and distinguish the native duration from both calendar clocks."""
    if str(item["tsunamiEventId"]) != str(event["noaa"]) or type(item["id"]) is not int:
        raise ValueError("Wrong NCEI event or report ID")
    if item["doubtful"] not in ("n", "y") or not item["locationName"].strip():
        raise ValueError("Unreviewed report flag or name")
    for key in ("travHours", "travMins"):
        value = item.get(key)
        if value is not None and (
            type(value) is not int or value < 0 or (key == "travMins" and value > 59)
        ):
            raise ValueError("Invalid native duration component")
    travel_state, duration = _travel(item)
    if travel_state in ("invalid_components", "nonpositive_duration"):
        raise ValueError("Unexpected travel components")
    native = datetime(
        item["year"], item["month"], item["day"], item["hour"], item["minute"], tzinfo=UTC
    ) + timedelta(seconds=item["second"])
    offset = (native - datetime.fromisoformat(event["utc"])).total_seconds()
    if abs(offset) > 10:
        raise ValueError("Report origin differs from catalog")
    kind = item["typeMeasurementId"]
    rid = f"ncei:{item['id']}"
    place = None
    position = _coordinates(item)
    if position == "reported_native_coordinates":
        # One source position per report. Coincidence cannot establish instrument identity.
        lat, lon = item["latitude"], item["longitude"]
        _, _, metres = GEOD.inv(event["lon"], event["lat"], lon, lat)
        place = dict(
            event_id=event["id"],
            site_id=rid,
            label=item["locationName"],
            latitude=lat,
            longitude=lon,
            distance_km=round(metres / 1000, 1),
            position_status="source_native_position",
            record_station_id=None,
            record_link=None,
        )
    elif position != "missing_coordinates":
        raise ValueError("Invalid NCEI position")
    minutes = duration if travel_state == "complete_positive" else None
    return dict(
        event_id=event["id"],
        report_id=rid,
        source="ncei",
        source_id=source,
        source_sha256=digest,
        site_id=rid if place else None,
        place_text=item["locationName"],
        gauge_kind={2: "tide_gauge", 3: "deep_ocean_gauge"}.get(kind, "other_or_unknown"),
        reported_minutes=minutes,
        reported_origin="ncei_native" if minutes is not None else None,
        reported_utc=None,
        reported_text=None,
        origin_offset_seconds=round(offset, 3),
        estimate_minutes=None,
        estimate_utc=None,
        estimate_text=None,
        reported_minus_estimate_minutes=None,
        source_flags=["doubtful"] if item["doubtful"] == "y" else [],
        ncei_fields={
            "measurement_type_id": kind,
            "report_id": str(item["id"]),
            "travel": {
                "hours": item.get("travHours"),
                "minutes": item.get("travMins"),
                "state": travel_state,
            },
            "arrival": _clock(item, "arr"),
            "maximum": _clock(item, "maxWaveArr"),
            "coordinates": position,
        },
    ), place


def check_inventory(reports: list[Row], receipt: Row) -> None:
    counts: Counter[str] = Counter()
    for row in reports:
        fields = row["ncei_fields"]
        counts["count"] += 1
        counts["doubtful"] += int("doubtful" in row["source_flags"])
        counts["missing_coordinates"] += int(row["site_id"] is None)
        for name in ("arrival", "maximum"):
            counts[f"{name}_dhm"] += int(fields[name]["state"] == "complete_components")
    if not reports or any(count != receipt[key] for key, count in counts.items()):
        raise ValueError("NCEI accounting mismatch")


def station(receipt: Row, url: str) -> tuple[Row, Row]:
    name = receipt["file"]
    dart = name.startswith("dart")
    identifier = name.split("_")[0].removeprefix("dart" if dart else "c")
    key = dict(event_id=KAMCHATKA, station_id=identifier, records_schema_version=STATION_SCHEMA)
    station = dict(
        **key,
        name=("DART " if dart else "CO-OPS ") + identifier,
        latitude=None,
        longitude=None,
        horizontal_datum="unknown",
        units="m" if dart else "unknown",
        vertical_reference="unknown",
        rows=receipt["samples"],
        product="native_file_inventory",
        products=None,
        sources=[{"source_id": name, "sha256": receipt["sha256"], "url": url}],
    )
    coverage = dict(
        **key,
        **receipt,
        time_basis="unknown",
        playback_allowed=False,
        provider_flags="unresolved",
        datum="unknown",
    )
    return station, coverage
