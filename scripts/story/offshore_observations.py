"""Screen four local offshore pilots against retained instrument files, never infer onsets."""

import argparse
import csv
import json
import math
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from scripts.story.grid_scenarios import CATALOG, INPUTS
from scripts.story.retain_travel import ROOT, STORY, digest

OUTPUT = STORY / "offshore-observations-v1"
MANIFEST = ROOT / "artifacts/provenance/paper-source-manifest-v5.csv"
type Record = dict[str, str]
type Data = dict[str, Any]
type Point = tuple[float, float]

# fmt: off
PINS = {
    MANIFEST: "79e17037640902ae29881140d7e31b174a9fe998d3eb1e05c4e3bc8d43dc246e",
    STORY / "pacific-coverage-v1/record-qc.csv":
        "fc19d7c30784658be3cbc9e855b73610c3d15f74b0f5b9ea922886278ce1e554",
    STORY / "pacific-coverage-v1/deployments.csv":
        "a45179d7455546af6a78147c5aecf6c09b63f65d8133456158098a1bb8114d9b",
    STORY / "pacific-observations-v1/water-levels.csv":
        "f6e65b70ffb8b72651fb2af42e6b2fbff4e2a006a3904ec4c2d89d052f950721",
    STORY / "pacific-observations-v1/dart-receipts.csv":
        "f03b5bf4106c44f58f6a465128036fdea4b5423d1667f15ea06d970e25671856",
    STORY / "pacific-observations-v1/dart-windows.csv":
        "e05952dbf021dd676b8930d81c307d7313a9982b830e8271cbcbc1b9b69e7eea",
}
# fmt: on

EVENTS = {
    "official20010623203314130_33": "atico",
    "usp000fshy": "tocopilla",
    "usp000jrsw": "hojancha",
    "usp000juhz": "haida",
}
# Source-use restrictions are specific to the named reconstruction, not provider quality.
FIT = {
    "atico": "Kahului_1615680",
    "tocopilla": "DART_ids_unconfirmed",
    "hojancha": "43413",
    "haida": "46419",
}
REFERENCES = {
    "atico": "https://nctr.pmel.noaa.gov/Pdf/tang2984_low_res.pdf#page=22",
    "tocopilla": "https://nctr.pmel.noaa.gov/chile20071114.html",
    "hojancha": "https://nctr.pmel.noaa.gov/costarica20120905/",
    "haida": "https://nctr.pmel.noaa.gov/queencharlotte20121027/",
}


def check(path: Path, pin: str) -> None:
    if path.resolve() != path or not path.is_file() or digest(path) != pin:
        raise ValueError(f"Receipt mismatch: {path.name}")


def frozen(path: Path) -> list[Record]:
    check(path, PINS[path])
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def model(case: str) -> tuple[list[Point], list[float], int]:
    """Read every archived sampled trace, including the product, mesh and clock variants."""
    directory = STORY / ("atico-pilot-v1" if case == "atico" else "sift-wave-v1")
    files = sorted(directory.glob("*.csv" if case == "atico" else f"{case}*.csv"))
    if len(files) != (4 if case == "atico" else 3):
        raise ValueError(f"Unexpected model run set: {case}")
    coords: set[Point] = set()
    bounds: list[float] = []
    for path in files:
        settings = json.loads(path.with_suffix(".json").read_bytes())
        if bounds and settings["bounds_deg_e_n"] != bounds:
            raise ValueError("Inconsistent solver domains")
        bounds = settings["bounds_deg_e_n"]
        traces: dict[tuple[str, str], list[int]] = {}
        points: set[Point] = set()
        with path.open(encoding="utf-8") as file:
            for row in csv.DictReader(file):
                key = row.get("arcmin", ""), row["probe"]
                if not math.isfinite(float(row["eta_m"])):
                    raise ValueError("Missing model sample")
                traces.setdefault(key, []).append(int(row["elapsed_s"]))
                points.add((float(row["lon_e"]), float(row["lat_n"])))
        if (
            len(points) != 3
            or (coords and points != coords)
            or any(t != list(range(0, 1441, 60)) for t in traces.values())
        ):
            raise ValueError("Probe identity or sampled clock changed")
        coords = points
    return sorted(coords), bounds, 1440


def distance(point: Point, target: Point) -> float:
    """Spherical distance in kilometres across the longitude seam."""
    x, y = point
    a, b = target
    h = (
        math.sin(math.radians(y - b) / 2) ** 2
        + math.cos(math.radians(y))
        * math.cos(math.radians(b))
        * math.sin(math.radians(x - a) / 2) ** 2
    )
    return 12742 * math.asin(math.sqrt(min(h, 1)))


def spatial(point: Point, bounds: list[float], probes: list[Point]) -> Record:
    x, y = point
    w, e, s, n = bounds
    if not (math.isfinite(x) and math.isfinite(y) and -90 <= y <= 90):
        raise ValueError("Invalid station position")
    km = min(distance(point, p) for p in probes)
    return dict(
        latitude=str(y),
        longitude=str(x),
        inside=str(w < x % 360 < e and s < y < n).lower(),
        nearest_probe_km=f"{km:.3f}",
        identical_probe=str(km < 1e-6).lower(),
    )


def timing(samples: list[tuple[float, bool]], origin: float, cadence: int) -> Record:
    """Audit actual timestamps over the preceding hour and closed 24-minute model window."""
    if cadence <= 0:
        raise ValueError("Nonpositive cadence")
    times = Counter(t for t, _ in samples)
    valid = sorted(t for t, usable in samples if usable and times[t] == 1)
    before = [t for t in valid if origin - 3600 <= t < origin]
    after = [t for t in valid if origin <= t <= origin + 1440]
    expected = (3600 + 1440) // cadence
    clip = before + after
    delta = max((later - prior for prior, later in zip(clip, clip[1:], strict=False)), default=0.0)
    return dict(
        total_rows=str(len(samples)),
        numeric_unique=str(len(valid)),
        duplicate_rows=str(len(samples) - len(times)),
        pre_hour=str(len(before)),
        post_24min=str(len(after)),
        reference_slots=str(expected),
        max_internal_gap_s=str(int(delta)) if len(clip) > 1 else "",
        first_s=str(round(valid[0] - origin, 3)) if valid else "",
        last_s=str(round(valid[-1] - origin, 3)) if valid else "",
    )


def archive(path: Path, origin: float) -> tuple[Point, Record]:
    """Decode only self-describing NTWC records. Both UTC representations must agree."""
    lines = path.read_text(encoding="utf-8").splitlines()
    name, code, provider, _, lat, lon, _ = lines[0].split()
    instrument, units, clock, period, interval, datum, _, flags = lines[1].split()
    if clock != "UTC" or "epoch" not in lines[3].lower():
        raise ValueError("Unresolved station clock")
    samples: list[tuple[float, bool]] = []
    for raw in lines[4:]:
        epoch, value, compact = raw.split()
        second = int(epoch)
        utc = datetime.fromtimestamp(second, UTC)
        if utc.strftime("%Y%m%d%H%M%S") != compact:
            raise ValueError("Conflicting UTC columns")
        samples.append((second, math.isfinite(float(value))))
    cadence = int(period.rstrip("+")) * (60 if interval == "min" else 1)
    station = code if code.upper() != "NONE" else path.name.split("_")[0]
    return (float(lon), float(lat)), dict(
        provider=provider,
        station=station,
        name=name,
        instrument=instrument,
        units=units,
        datum=datum,
        provider_qc=flags,
        cadence_s=str(cadence) + ("+" if "+" in period else ""),
        **timing(samples, origin, cadence),
    )


def coops(path: Path, url: str, origin: float) -> tuple[Point, Record]:
    """Read CO-OPS metadata and exact UTC rows. Never pool coincident gauge products."""
    data = json.loads(path.read_bytes())
    meta = data["metadata"]
    query = parse_qs(urlsplit(url).query)
    if (
        query["station"] != [meta["id"]]
        or query["time_zone"] != ["gmt"]
        or query["units"] != ["metric"]
    ):
        raise ValueError("CO-OPS identity, clock or units mismatch")
    cadence = {"one_minute_water_level": 60, "water_level": 360}[query["product"][0]]
    samples: list[tuple[float, bool]] = []
    quality = Counter[str]()
    for item in data["data"]:
        t = datetime.fromisoformat(item["t"]).replace(tzinfo=UTC).timestamp()
        value = item.get("v", "")
        samples.append((t, bool(value) and math.isfinite(float(value))))
        if origin - 3600 <= t <= origin + 1440:
            quality[str(item.get("q", "unknown")) + "/" + item.get("f", "unknown")] += 1
    return (float(meta["lon"]), float(meta["lat"])), dict(
        provider="CO-OPS",
        station=meta["id"],
        name=meta["name"],
        instrument=query["product"][0],
        units="m",
        datum=query["datum"][0],
        provider_qc=json.dumps(quality, sort_keys=True),
        cadence_s=str(cadence),
        **timing(samples, origin, cadence),
    )


def exclusion(case: str, station: str) -> str:
    if (case, station) in {("atico", "1615680"), ("hojancha", "43413"), ("haida", "46419")}:
        return "source_fit"
    if case == "tocopilla" and station in ("32401", "32412"):
        return "inversion_membership_unresolved"
    return "independence_not_demonstrated"


def run() -> tuple[list[Record], list[Record]]:
    check(CATALOG, INPUTS[CATALOG])
    catalog = {e["event_id"]: e for e in json.loads(CATALOG.read_bytes())["events"]}
    windows = frozen(MANIFEST)
    receipts = frozen(STORY / "pacific-coverage-v1/record-qc.csv")
    deployments = frozen(STORY / "pacific-coverage-v1/deployments.csv")
    screening = frozen(STORY / "pacific-observations-v1/water-levels.csv")
    darts = frozen(STORY / "pacific-observations-v1/dart-windows.csv")
    saved = frozen(STORY / "pacific-observations-v1/dart-receipts.csv")
    rows: list[Record] = []
    summary: list[Record] = []
    for eid, case in EVENTS.items():
        event = catalog[eid]
        origin = event["origin_time_utc"]
        epoch = datetime.fromisoformat(origin).timestamp()
        probes, bounds, end = model(case)
        arrivals = event["arrivals"]
        report = CATALOG.parent / arrivals["path"]
        check(report, arrivals["sha256"])
        reports = json.loads(report.read_bytes())
        if reports["event_id"] != eid or reports["origin_time_utc"] != origin:
            raise ValueError("Report identity changed")
        selected = [r for r in reports["reports"] if r["reported_minutes"] is not None]
        files = {
            r["source_id"]: r
            for r in windows
            if "/windows-v1/" in r["local_path"] and eid in Path(r["local_path"]).parts
        }
        if len(files) != sum(
            "/windows-v1/" in r["local_path"] and eid in Path(r["local_path"]).parts
            for r in windows
        ):
            raise ValueError("Duplicate archived source ID")
        for sid, meta in sorted(files.items()):
            path = ROOT / meta["local_path"]
            check(path, meta["sha256"])
            if path.suffix == ".dat":
                rows.append(
                    dict(
                        event_id=eid,
                        origin_utc=origin,
                        source_id=sid,
                        file=path.name,
                        sha256=meta["sha256"],
                        disposition="headerless_identity_and_clock_unresolved",
                        numeric_rows_unparsed=str(len(path.read_bytes().splitlines())),
                    )
                )
                continue
            if path.suffix == ".json":
                location, info = coops(path, meta["url"], epoch)
            else:
                location, info = archive(path, epoch)
            if info["station"] == "32401":
                (reported,) = [p for p in reports["places"] if "32401" in p["label"]]
                info["report_offset_km"] = (
                    f"{distance(location, (reported['longitude'], reported['latitude'])):.3f}"
                )
            info["independence"] = exclusion(case, info["station"])
            position = spatial(location, bounds, probes)
            reason = "outside_domain" if position["inside"] == "false" else "different_from_probe"
            if position["identical_probe"] == "true":
                raise ValueError("Previously unscreened colocated station requires review")
            rows.append(
                dict(
                    event_id=eid,
                    origin_utc=origin,
                    source_id=sid,
                    file=path.name,
                    sha256=meta["sha256"],
                    disposition=reason,
                    numeric_rows_unparsed="",
                    **info,
                    **position,
                )
            )
        assets = [r for r in receipts if r["event_id"] == eid]
        for asset in assets:
            if files[asset["source_id"]]["sha256"] != asset["source_sha256"]:
                raise ValueError("Derived station provenance mismatch")
        changed = 0
        if assets:
            bundle = event["records"]
            folder = CATALOG.parent / bundle["bundle_id"]
            check(folder / "manifest.json", bundle["manifest_sha256"])
            manifest = json.loads((folder / "manifest.json").read_bytes())
            if (
                manifest["event"]["event_id"] != eid
                or manifest["event"]["origin_time_utc"] != origin
            ):
                raise ValueError("Station bundle event or UTC changed")
            current = {item["path"]: item["sha256"] for item in manifest["assets"]}
            for asset in assets:
                path = CATALOG.parent / asset["asset_path"]
                pin = current[path.relative_to(folder).as_posix()]
                check(path, pin)
                changed += int(pin != asset["asset_sha256"])
        (dep,) = [r for r in deployments if r["event_id"] == eid]
        if dep["origin_utc"] != origin or any(d["event_id"] == eid for d in darts):
            raise ValueError("Changed date screen or telemetry cohort")
        candidate = json.loads(dep["strict_inside_candidates_json"])
        station_ids = {row["group"] for row in candidate}
        indexed = [
            r["filename"]
            for r in saved
            if r["filename"].split("t")[0] in station_ids
            and r["filename"].endswith(f"{origin[:4]}.txt.gz")
        ]
        x = [r for r in rows if r["event_id"] == eid]
        valid = [r for r in x if r.get("inside") == "true" and int(r["post_24min"]) > 0]
        summary.append(
            dict(
                event_id=eid,
                case=case,
                origin_utc=origin,
                solver_elapsed_zero="scenario_only",
                bounds_e_n=json.dumps(bounds),
                probes_e_n=json.dumps(probes),
                last_sample_s=str(end),
                archive_files=str(len(x)),
                headerless=str(sum("inside" not in r for r in x)),
                coops_files=str(sum(r.get("provider") == "CO-OPS" for r in x)),
                served_records=str(len(assets)),
                changed_since_prior_qc=str(changed),
                reported_rows=str(len(selected)),
                reports_le24min=str(sum(0 <= float(r["reported_minutes"]) <= 24 for r in selected)),
                historical_deployment_leads=str(len(candidate)),
                station_year_receipt_hits=str(len(indexed)),
                coops_wider_numeric_receipts=str(
                    sum(r["event_id"] == eid and r["state"] == "numeric" for r in screening)
                ),
                in_domain_with_numeric=str(len(valid)),
                nearest_in_domain_km=str(
                    min((float(r["nearest_probe_km"]) for r in valid), default="")
                ),
                source_fitting=FIT[case],
                reference=REFERENCES[case],
                distinct_header_tokens_in_domain=str(len({r["station"] for r in valid})),
                colocated_independent="0",
                validation="withheld",
            )
        )
    if len({r["sha256"] for r in rows}) != len(rows):
        raise ValueError("Identical bytes must not contribute separate evidence")
    if len(rows) != 240 or len({r["source_id"] for r in rows}) != len(rows):
        raise ValueError("Unexpected source roster")
    return rows, summary


def build(out: Path) -> None:
    if out.resolve() != out.absolute() or out.exists() and any(out.iterdir()):
        raise ValueError("Use a fresh output directory")
    rows, summary = run()
    out.mkdir(parents=True, exist_ok=True)
    hashes: dict[str, str] = {}
    for name, records in (("windows.csv", rows), ("events.csv", summary)):
        path = out / name
        columns = list(dict.fromkeys(key for row in records for key in row))
        with path.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
            writer.writeheader()
            writer.writerows(records)
        hashes[name] = digest(path)
    with (out / "audit.json").open("x", encoding="utf-8") as out_file:
        json.dump(
            dict(
                inputs={p.relative_to(ROOT).as_posix(): pin for p, pin in PINS.items()},
                outputs=hashes,
                raw_files=len(rows),
                catalog_sha256=INPUTS[CATALOG],
                actual_model_inputs={
                    p.relative_to(ROOT).as_posix(): digest(p)
                    for folder in (STORY / "sift-wave-v1", STORY / "atico-pilot-v1")
                    for p in sorted(folder.glob("*.csv"))
                },
                eligibility_rule=(
                    "Require verified deployment, matching probe and clock, "
                    "QC and independent source evidence"
                ),
                eligible=0,
                reference_window_s=[-3600, 1440],
                time_policy="UTC search anchored to catalog origin, not a historical solver clock",
                matching_policy="only colocated points; no adjustment to tide datum or model time",
                mode="modelled vertical displacement vs measured level, not an onset score",
                station_identities="provider codes recur across products, days and routes",
            ),
            out_file,
            sort_keys=True,
            indent=2,
        )
        out_file.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUTPUT)
    build(parser.parse_args().out)
