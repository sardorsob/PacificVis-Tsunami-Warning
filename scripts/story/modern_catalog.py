"""Crosswalk the frozen educational extension without joining the research cohort."""

import csv
import json
import subprocess
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

from analysis.story.bathymetry import haversine_m

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data/raw/extension-v1"
CACHE = ROOT / "data/interim/extension-v1"
SOURCES = {
    "events.json": (
        "https://www.ngdc.noaa.gov/hazel/hazard-service/api/v1/tsunamis/events?minYear=2019&maxYear=2026",
        "bdd4aa2abc3779b36f9ef6bc0a0b53f34ef22301ccde73a26ece9bc59ed06e9f",
    ),
    "us.csv": (
        "https://earthquake.usgs.gov/fdsnws/event/1/query?format=csv&starttime=2019-01-01&endtime=2026-12-25&minmagnitude=6.5&orderby=time-asc&catalog=us",
        "4ccf98e49abfdf11dbab3161f98c4878a71f55f470efe5b582607ed1967ff792",
    ),
}


def read(name: str) -> str:
    data = (RAW / name).read_bytes()
    if sha256(data).hexdigest() != SOURCES[name][1]:
        raise ValueError(f"Review revised snapshot: {name}")
    return data.decode()


def catalog() -> list[dict[str, str]]:
    us = list(csv.DictReader(read("us.csv").splitlines()))
    noaa = json.loads(read("events.json"))
    if len(noaa["items"]) != noaa["totalItems"] or noaa["totalPages"] != 1:
        raise ValueError("Partial event catalog")
    result: list[dict[str, str]] = []
    for n in noaa["items"]:
        if not (
            81 <= n["regionCode"] <= 89
            and n.get("eventValidity") == 4
            and n.get("causeCode") == 1
            and n.get("eqMagnitude", 0) >= 6.5
        ):
            continue
        ts = datetime(
            n["year"], n["month"], n["day"], n["hour"], n["minute"], tzinfo=UTC
        ) + timedelta(seconds=n["second"])
        matches = [
            r
            for r in us
            if r["locationSource"] == "us"
            and r["status"] == "reviewed"
            and r["type"] == "earthquake"
            and abs((ts - datetime.fromisoformat(r["time"])).total_seconds()) <= 10
            and float(
                haversine_m(
                    n["longitude"], n["latitude"], float(r["longitude"]), float(r["latitude"])
                )
            )
            <= 50000
            and abs(n["eqMagnitude"] - float(r["mag"])) <= 0.3
        ]
        if len(matches) != 1:
            raise ValueError(f"Review match for {n['id']}")
        result.append(dict(matches[0], noaa=str(n["id"]), reports=str(n["numRunups"])))
    if len({r["id"] for r in result}) != len(result):
        raise ValueError("Duplicate origin")
    return sorted(result, key=lambda r: r["time"])


def acquire() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for name, (url, pin) in SOURCES.items():
        if not (RAW / name).exists():
            raw = subprocess.run(
                ["curl", "-fsSL", "--max-time", "120", url], capture_output=True, check=True
            ).stdout
            if sha256(raw).hexdigest() != pin:
                raise ValueError(f"Upstream snapshot changed for {name}")
            (RAW / name).write_bytes(raw)


if __name__ == "__main__":
    acquire()
    print(len(catalog()))
