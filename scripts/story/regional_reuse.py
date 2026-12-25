"""Inventory uncommitted grid inputs and built samples locally. Grants no permissions."""

import argparse
import csv
import gzip
import json
from collections import Counter
from pathlib import Path
from typing import Any

from analysis.story.bathymetry import REFINEMENT_HASH
from analysis.story.historical_relief import ETOPO_SHA256
from scripts.story.fine_relief import FINE_PIN, MANIFEST, TILES
from scripts.story.preview_tsusy import verified
from scripts.story.regional_qc import FILES, RAW
from scripts.story.regional_review import PIN
from scripts.story.regional_wave import BASE
from scripts.story.retain_travel import ROOT, digest
from scripts.story.sift_wave import CATALOG, CATALOG_SHA256

DEST = ROOT / "data/interim/regional-qc-v1/review.json"


def review() -> dict[str, Any]:
    raw = ROOT / "data/raw"
    pins = {
        raw / "etopo/ETOPO2v2c_i2_LSB.zip": ETOPO_SHA256,
        raw / "gebco/earth_gebco_06m_p.grd": REFINEMENT_HASH,
        ROOT / CATALOG: CATALOG_SHA256,
    }
    for station, (filename, pin, meta) in FILES.items():
        pins[RAW / filename] = pin
        pins[RAW / (station + ".das")] = meta
    tiles = json.loads(verified(MANIFEST, FINE_PIN))["sha256"]
    for name, pin in tiles.items():
        pins[TILES / name] = pin
    pairs = BASE / "paired"
    for event, entry in json.loads(verified(pairs / "index.json", PIN)).items():
        pins[pairs / (event + ".bin")] = entry["sha256"]
    for path, expected in pins.items():
        if path.is_symlink() or digest(path) != expected:
            raise ValueError(f"Changed dependency {path.name}")

    with (ROOT / "artifacts/provenance/paper-source-manifest.csv").open() as f:
        ledger = {r["source_id"]: r for r in csv.DictReader(f)}
    samples = ROOT / "app/dist/samples"
    data = samples / "data"
    built: dict[str, str] = {}
    for p in sorted(samples.rglob("*")):
        if p.is_symlink():
            raise ValueError("Unexpected link")
        if p.is_file():
            built[p.relative_to(samples).as_posix()] = digest(p)
    if not (data / "events.json").is_file() or set(pins.values()).intersection(built.values()):
        raise ValueError("Missing sample build or unexpected grid or pressure bytes")
    sources: dict[str, list[str]] = {}
    counts: Counter[str] = Counter()
    for m in sorted(data.glob("records-*/manifest.json")):
        bundle = json.loads(m.read_bytes())
        counts["bundles"] += 1
        for asset in bundle["assets"]:
            rel = (m.parent / asset["path"]).relative_to(samples).as_posix()
            if built[rel] != asset["sha256"]:
                raise ValueError("Asset changed")
        for station in bundle["stations"]:
            key = (
                (m.parent / "stations" / (station["station_id"] + ".csv.gz"))
                .relative_to(samples)
                .as_posix()
            )
            if key in sources or key not in built:
                raise ValueError("Duplicate or missing station")
            sources[key] = []
            with gzip.open(samples / key, "rt") as stream:
                if sum(1 for _ in csv.DictReader(stream)) != station["rows"]:
                    raise ValueError("Station count mismatch")
            counts["rows"] += station["rows"]
            counts[station["product"]] += 1
            for item in station.get("sources", [station["source"]]):
                sid = item["source_id"]
                if ledger[sid]["sha256"] != item["sha256"]:
                    raise ValueError("Mismatched source")
                source = (ROOT / ledger[sid]["local_path"]).resolve()
                if not source.is_relative_to(raw.resolve()):
                    raise ValueError("Source outside raw directory")
                original = verified(source, item["sha256"])
                if station["product"] == "archive_window":
                    header = original.splitlines()
                    if header[0].split()[2] != b"NOS":
                        raise ValueError("Review archive provider")
                    counts["header " + header[2].decode("ascii")] += 1
                else:
                    quality = {r.get("q") for r in json.loads(original)["data"]}
                    if station["product"] == "water_level" and quality == {"v"}:
                        counts["q verified"] += 1
                    elif station["product"] == "one_minute_water_level" and quality == {None}:
                        counts["preliminary product"] += 1
                    else:
                        raise ValueError("Review product quality flags")
                sources[key].append(sid)
                counts[ledger[sid]["publisher"]] += 1
            if station["source"]["source_id"] not in sources[key]:
                raise ValueError("Missing primary source")
    if not sources or set(sources) != {k for k in built if k.endswith(".csv.gz")}:
        raise ValueError("Unmatched station files")
    return dict(
        release="withheld",
        dependencies={p.relative_to(ROOT).as_posix(): v for p, v in pins.items()},
        sample_files=built,
        sample_data_bytes=sum((samples / k).stat().st_size for k in built if k.startswith("data/")),
        station_sources=sources,
        counts=counts,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEST)
    out = parser.parse_args().out
    result = review()
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x") as f:
        json.dump(result, f, indent=2, sort_keys=True)
        f.write("\n")
    print(result["counts"], len(result["sample_files"]), result["sample_data_bytes"])
