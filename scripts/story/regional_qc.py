"""Fixed-clock retrospective DART pressure comparison. Never infer an arrival."""

import argparse
import csv
import gzip
import io
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np

from analysis.story.bathymetry import FloatArray
from analysis.story.historical_relief import ETOPO_SHA256
from scripts.story.audit_pacific_dart import INVENTORY_SHA256
from scripts.story.fine_relief import FINE_PIN
from scripts.story.haida_dart import ARCHIVE, SCREEN, SCREEN_PIN, slots
from scripts.story.preview_tsusy import verified
from scripts.story.regional_export import VARIANTS, margin
from scripts.story.regional_review import PIN
from scripts.story.regional_wave import CASES, IDS, OUT, STATIONS
from scripts.story.retain_travel import ROOT, STORY, digest
from scripts.story.sift_wave import CATALOG_SHA256, SOLVER_SHA256

RAW = ROOT / "data/raw/regional-qc-v1"
TARGET = STORY / "regional-qc-v1"
FILES = {
    "32411": (
        "32411_20110516to20120913_qc.csv.gz",
        "d221d0b41c2d3cf1aef81807cc005ad38c1b3a09dcefa8df3335f651afefc44c",
        "d053e412ac59646a34643fe2acab7d403fe6bd4f091b97af3b74731e1c03b965",
    ),
    "32412": (
        "32412_20071101to20091009_qc.csv.gz",
        "c821f6b82334e460281ef6308f29ef52857833c2f162c08808f9a8955949f351",
        "917dbc95eca7d249b0995ce38973bb0c3023dc3bc12b0182087a7816476bbcc6",
    ),
    "46407": (
        "46407_20121005to20140307_qc.csv.gz",
        "5227cf8f112f90890803ce992c6576b3f098e4031cbc0491ecae4bdc36831f25",
        "05c74025bd16bf70899c3babe6f988c8af844f628327044ea893b79c66283b36",
    ),
    "46404": (
        "46404_20121007to20131119_qc.csv.gz",
        "9e49595c2f5ed6db7242ec3500f978a2168cecd35c44f086fc8b0ee4e8936405",
        "d6f4697a43181f2100c4e2696315845bdb2cbfc7fa758bdaadf4433169686541",
    ),
}
MODELS = "d16bdd83be73ccbf9f76343a5450c365abee34196ef38f647f156d22ac64327c"
ORIGIN = datetime.fromisoformat("2012-10-28T03:04:08.820Z")
FACTOR = 1025 * 9.81 / 10000  # hydrostatic dbar per metre
type Record = dict[str, Any]


def inventory() -> list[Record]:
    index = json.loads(verified(OUT / "index.json", PIN))
    records = json.loads(verified(ARCHIVE, INVENTORY_SHA256))["regions"]["Pacific"]["deployments"]
    events = csv.DictReader(verified(SCREEN, SCREEN_PIN).decode().splitlines())
    rows: list[Record] = []
    for event in events:
        key = event["case"]
        if key not in CASES:
            continue
        origin = datetime.fromisoformat(event["origin_utc"])
        if key == "haida" and (origin != ORIGIN or event["source_fitting"] != "46419"):
            raise ValueError("Source roster or origin changed")
        (w, e, s, n), (left, right, b, t), _, _ = CASES[key]
        for d in records:
            x, y = d["longitude"] % 360, d["latitude"]
            if d["start"] < origin.date().isoformat() < d["end"] and w < x < e and s < y < n:
                rows.append(
                    dict(
                        case=key,
                        origin=event["origin_utc"],
                        station=d["group"],
                        edge_km=margin(CASES[key][0], (x, x, y, y)),
                        screen_km=index[IDS[key]]["speed_screen_km"],
                        deployment=d["id"],
                        lon_e=x,
                        lat_n=y,
                        in_view=left < x < right and b < y < t,
                        fit_named=d["group"] == event["source_fitting"],
                    )
                )
    return rows


def pressure(station: str, origin: datetime) -> dict[datetime, float]:
    filename, pin, meta = FILES[station]
    attrs = verified(RAW / (station + ".das"), meta).decode()
    row = next(r for r in inventory() if r["station"] == station)
    for key, expected in (("lat", row["lat_n"]), ("lon", row["lon_e"] - 360)):
        match = re.search(rf"Float64 geospatial_{key}_min ([-0-9.]+);", attrs)
        if not match or abs(float(match[1]) - expected) > 1e-7 or row["deployment"] not in attrs:
            raise ValueError("Deployment metadata mismatch")
    buf = verified(RAW / filename, pin)
    values: dict[datetime, float] = {}
    start = (origin - timedelta(days=14, hours=2)).isoformat()[:19].encode()
    stop = (origin + timedelta(hours=4)).isoformat()[:19].encode()
    with gzip.GzipFile(fileobj=io.BytesIO(buf)) as stream:
        for line in stream:
            if line[:19] > stop:
                break
            if not start <= line[:19] <= stop:
                continue
            stamp, a, b, c, _ = line.decode().split()
            when = datetime.fromisoformat(stamp)
            observed, tide, residual = map(float, (a, b, c))
            if when in values or when.second % 15 or when.microsecond or not stamp.endswith("Z"):
                raise ValueError("Duplicate or off-grid UTC sample")
            if 0 < observed <= 6894 and 0 < tide <= 6894 and abs(residual) <= 6894:
                if abs(observed - tide - residual) > 0.000151:
                    raise ValueError("Pressure does not reconcile")
                values[when] = residual
    return values


def models(row: Record) -> tuple[dict[str, FloatArray], Record]:
    """Verify the scenario, geometry, timing and wet probe before using a trace."""
    case = row["case"]
    original = row["station"] == "46404"
    folder = OUT if original else STORY / "regional-probes-v1"
    if original:
        bounds, _, duration, _ = CASES[case]
        point = (231.22, 45.8525)
    else:
        bounds, duration, point = STATIONS[case]
    x, y = point
    if row["fit_named"] or abs(x - row["lon_e"]) > 1e-7 or abs(y - row["lat_n"]) > 1e-7:
        raise ValueError("Unmatched or fitted probe")
    edge = margin(bounds, (x, x, y, y))
    pins = json.loads(verified(OUT / "audit.json", MODELS))["models"]
    ref = case + "-baseline.json"
    source = json.loads(verified(OUT / ref, pins[ref]))
    traces: dict[str, FloatArray] = {}
    receipt: dict[str, str] = {}
    limits: list[float] = []
    forcing = set[str]()
    for v in VARIANTS:
        name = f"{case}-{v}"
        for ext in ("json", "csv"):
            file = name + "." + ext
            receipt[file] = digest(folder / file)
            if original and receipt[file] != pins[file]:
                raise ValueError("Original model changed")
        m = json.loads((folder / (name + ".json")).read_bytes())
        grid = 6 if v == "mesh" else 4
        if (
            m["case"] != case
            or m["variant"] != v
            or m["solver_sha256"] != SOLVER_SHA256
            or m["catalog"] != CATALOG_SHA256
            or m["units_si_deg"] != source["units_si_deg"]
            or m["bounds_deg_e_n"] != list(bounds)
            or m["horizon_s"] != 60 * duration
            or m["target_cfl"] != (0.375 if v.endswith("time") else 0.75)
            or m["relief"] != (FINE_PIN if v.startswith("product") else ETOPO_SHA256)
            or m["grid_arcmin"] != [grid]
            or m["minimum_model_depth_m_by_grid"][str(grid)][3] < 100
        ):
            raise ValueError("Model controls differ")
        forcing.add(m["dtopo_sha256"])
        limits.append(m["max_initial_depth_linear_wave_distance_km"])
        with (folder / (name + ".csv")).open() as stream:
            rows = [r for r in csv.DictReader(stream) if r["probe"] == "p4"]
        if [int(r["elapsed_s"]) for r in rows] != list(range(0, duration * 60, 60)) or any(
            (float(r["lon_e"]), float(r["lat_n"])) != point or int(r["arcmin"]) != grid
            for r in rows
        ):
            raise ValueError("Probe clock or location changed")
        traces[v] = np.array([float(r["eta_m"]) for r in rows]) * FACTOR
    if len(forcing) != 1 or edge <= max(limits):
        raise ValueError(f"Check forcing and boundary for {case}: {edge} vs {max(limits)}")
    return traces, dict(hashes=receipt, bounds=bounds, edge_km=edge, screen_km=max(limits))


def compare(
    values: dict[datetime, float],
    origin: datetime,
    minutes: int,
    traces: dict[str, FloatArray],
    end: int,
) -> Record:
    before = slots(origin - timedelta(minutes=minutes), origin, 15)
    stamps = slots(origin, origin + timedelta(seconds=end), 15)
    if any(t not in values for t in before + stamps):
        raise ValueError("Incomplete pressure window")
    times = np.array([(t - origin).total_seconds() for t in stamps])
    offset = float(np.median([values[t] for t in before]))
    y = np.array([values[t] for t in stamps]) - offset
    result: Record = dict(
        origin=origin.isoformat(),
        baseline_minutes=minutes,
        n=len(y),
        offset_dbar=offset,
        observed_signed_peak_dbar=float(y[np.argmax(abs(y))]),
        observed_abs_peak_dbar=float(np.max(abs(y))),
        observed_abs_peak_s=float(times[np.argmax(abs(y))]),
    )
    for v in ("zero", *VARIANTS):
        x = (
            np.zeros_like(y)
            if v == "zero"
            else np.interp(times, np.arange(0, end + 1, 60), traces[v])
        )
        result[v] = dict(
            rmse_dbar=float(np.sqrt(np.mean((x - y) ** 2))),
            mae_dbar=float(np.mean(abs(x - y))),
            signed_peak_dbar=float(x[np.argmax(abs(x))]) if v != "zero" else None,
            peak_s=float(times[np.argmax(abs(x))]) if v != "zero" else None,
            abs_peak_dbar=float(np.max(abs(x))),
        )
    return result


def audit() -> Record:
    cohort = inventory()
    if {r["deployment"] for r in cohort if r["in_view"] and not r["fit_named"]} != {
        "46404_20121007to20150308"
    }:
        raise ValueError("Recheck historical matches")
    support: dict[str, Record] = {}
    comparisons: dict[str, Record] = {}
    for row in cohort:
        station = row["station"]
        if station not in FILES:
            continue
        start = datetime.fromisoformat(row["origin"])
        samples = pressure(station, start)
        traces, receipt = models(row)
        end = (len(traces["baseline"]) - 1) * 60
        runs = [compare(samples, start, m, traces, end) for m in (60, 30, 120)]
        controls: list[Record] = []
        for i in range(1, 15):
            day = start - timedelta(days=i)
            if all(
                t in samples
                for t in slots(day - timedelta(hours=1), day + timedelta(seconds=end), 15)
            ):
                controls.append(compare(samples, day, 60, traces, end))
            else:
                controls.append(dict(origin=day.isoformat(), excluded="incomplete"))
        comparisons[station] = dict(
            case=row["case"], models=receipt, runs=runs, prior_days=controls
        )
        before = slots(start - timedelta(hours=1), start, 15)
        after = slots(start, start + timedelta(hours=4), 15)
        filename, pin, meta = FILES[station]
        base = "https://www.ngdc.noaa.gov/thredds/"
        suffix = "dart_bpr/processed/" + station + "/" + filename.removesuffix(".csv.gz")
        support[station] = dict(
            file=filename,
            sha256=pin,
            metadata_sha256=meta,
            source=base + "fileServer/" + suffix + ".csv.gz",
            metadata=base + "dodsC/" + suffix + ".nc.das",
            preceding_1h=sum(t in samples for t in before),
            following_4h=sum(t in samples for t in after),
        )
    if support.keys() != FILES.keys():
        raise ValueError("Missing deployment")

    return dict(
        inputs=dict(
            pressure=support,
            models=MODELS,
            inventory=INVENTORY_SHA256,
            events=SCREEN_PIN,
        ),
        deployment_screen=cohort,
        comparisons=comparisons,
        dbar_per_m=FACTOR,
        scope="Pressure diagnostic assuming catalog time. Independence unconfirmed.",
        validated_arrivals=0,
        release="withheld",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=TARGET)
    out = parser.parse_args().out
    report = audit()
    out.mkdir(parents=True, exist_ok=True)
    with (out / "audit.json").open("x") as f:
        json.dump(report, f, indent=2, sort_keys=True, allow_nan=False)
        f.write("\n")
