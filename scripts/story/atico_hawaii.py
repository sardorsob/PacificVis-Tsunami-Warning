"""Screen place-level Atico reports against separate NOAA CO-OPS records."""

import csv
import json
from collections import Counter
from datetime import datetime, timedelta
from statistics import pstdev
from typing import Any

from analysis.story.bathymetry import BathymetryGrid, source_cell
from analysis.story.historical_relief import load_etopo
from scripts.story.fine_relief import load_fine
from scripts.story.retain_travel import ROOT, STORY
from scripts.story.sift_wave import check_pin

RAW = ROOT / "data/raw/atico-hawaii-v1"
OUT = STORY / "atico-hawaii-v1"
REPORT = ROOT / "data/interim/story-index/story-arrivals-v2/official20010623203314130_33.json"
RECEIPT = "e43d29794a8abfb3c8ef6d26d1f73fff08704b07d402d87bffcaa3cca7b2cb4d"
REPORT_PIN = "8ebbcba7d9d4b15439604ff45df2de16015b88742fb93572319962bb73a26c32"


def window(obs: dict[str, Any], tide: dict[str, float], start: datetime) -> dict[str, Any]:
    keys = [(start + timedelta(minutes=i * 6)).strftime("%Y-%m-%d %H:%M") for i in range(30)]
    flags = Counter(obs[t]["f"] for t in keys)
    if any(obs[t]["q"] != "v" for t in keys):
        raise ValueError("Unverified level")
    residual = [float(obs[t]["v"]) - tide[t] for t in keys if obs[t]["f"] == "0,0,0,0"]
    return dict(
        flags=dict(flags),
        clean=len(residual),
        centered_rms_mm=round(1000 * pstdev(residual), 2) if len(residual) == 30 else None,
    )


def support(grid: BathymetryGrid, lon: float, lat: float) -> str:
    try:
        i, j = source_cell(grid, lon, lat)
    except ValueError as exc:
        if "dry or NoData" not in str(exc):
            raise
        return "dry or missing"
    count = int((grid.elevation_m[i - 1 : i + 2, j - 1 : j + 2] < 0).sum())
    return f"wet with {count}/9 wet pixels"


def audit() -> dict[str, Any]:
    check_pin(RAW / "receipt.json", RECEIPT)
    check_pin(REPORT, REPORT_PIN)
    reports = json.loads(REPORT.read_bytes())["reports"]
    files: dict[str, Any] = {}
    for name, entry in json.loads((RAW / "receipt.json").read_bytes()).items():
        check_pin(RAW / name, entry["sha256"])
        files[name] = json.loads((RAW / name).read_bytes())
    grids = {"etopo2": load_etopo(ROOT), "gebco2": load_fine()}
    result = {}
    for sid, city in (("1612340", "Honolulu"), ("1617760", "Hilo")):
        (report,) = [r for r in reports if r["place_text"] == city + ", HI"]
        anchor = datetime.fromisoformat(report["reported_utc"])
        levels = files[sid + "-water_level.json"]
        meta = levels["metadata"]
        obs = {r["t"]: r for r in levels["data"]}
        tide = {r["t"]: float(r["v"]) for r in files[sid + "-predictions.json"]["predictions"]}
        if not (
            meta["id"] == sid
            and len(obs) == len(levels["data"]) == len(tide) == 480
            and obs.keys() == tide.keys()
            and report["site_id"] is None
            and "No data" in files[sid + "-one_minute_water_level.json"]["error"]["message"]
        ):
            raise ValueError("Station or sample support changed")
        result[sid] = dict(
            station=meta,
            report=report["report_id"],
            utc=report["reported_utc"],
            support={
                k: support(g, float(meta["lon"]), float(meta["lat"])) for k, g in grids.items()
            },
            before=window(obs, tide, anchor - timedelta(hours=3)),
            after=window(obs, tide, anchor),
            status="Place only. Outside model domain and duration. No validation.",
            one_minute="No data returned",
            release="withheld",
        )
    folder = STORY / "offshore-observations-v1"
    table = folder / "windows.csv"
    check_pin(table, json.loads((folder / "audit.json").read_bytes())["outputs"]["windows.csv"])
    candidates: list[dict[str, str]] = []
    with table.open() as stream:
        for row in csv.DictReader(stream):
            if row["inside"] != "true" or not int(row["post_24min"]):
                continue
            cells = {
                k: support(g, float(row["longitude"]), float(row["latitude"]))
                for k, g in grids.items()
            }
            candidates.append(dict(source_id=row["source_id"], station=row["station"], **cells))
    return {"hawaii": result, "regional_records": candidates}


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    with (OUT / "audit.json").open("x") as handle:
        handle.write(json.dumps(audit(), indent=2, allow_nan=False) + "\n")
    (OUT / "receipt.json").write_bytes((RAW / "receipt.json").read_bytes())
