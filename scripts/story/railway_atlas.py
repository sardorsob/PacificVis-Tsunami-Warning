"""Create a new allowlisted public derivative, never copy an app build or raw record."""

import argparse
import csv
import gzip
import json
import re
import shutil
from collections import Counter
from hashlib import sha256
from pathlib import Path
from typing import Any

import numpy as np
from pyproj import Transformer

from analysis.story.atlas import DISPLAY_CRS
from analysis.story.bathymetry import REFINEMENT_HASH
from analysis.story.historical_relief import load_etopo
from scripts.story.export_grid_pairs import RECORD
from scripts.story.fine_relief import load_fine
from scripts.story.preview_tsusy import HEIGHT, WIDTH, pixel_centres, verified
from scripts.story.retain_travel import ROOT, STORY, digest

SRC = ROOT / "app/railway"
CACHE = ROOT / "data/interim"
# Concatenation in sorted relative path order, independently checked against local grid pins.
INDEX = "3e41d2fa3b97344f8cb26baa8475a14bbe7b75c226d0eada4104ce7f98d17e4d"
ROSTER = "38d6f824934e8e1d0d2d993e58ee2e3b56940dd62e55a9c4811535511e0954e9"
USGS = "7aa59235c59fdfd80a8e98721fcbd7352338173bc70447fc4b0725df2b7a515f"
STANDARD = "scale-v1/approved"
ALT = "grid-alternatives-v1/approved"
STATIC = ("index.html", "atlas.css", "atlas.js")
RUNTIME = ("server.mjs", "Dockerfile", "railway.toml", ".dockerignore")
type Entry = dict[str, Any]


def catalog() -> dict[str, Entry]:
    origin = ROOT / "data/raw/usgs/ntwc-1996-2018-m65-all-depth.csv"
    rows = csv.DictReader(verified(origin, USGS).decode().splitlines())
    us = {r["id"]: r for r in rows if r["locationSource"] == "us" and r["type"] == "earthquake"}
    roster = verified(STORY / "regional-wave-v1/events.csv", ROSTER)
    events: dict[str, Entry] = {}
    proj = Transformer.from_crs("EPSG:4326", DISPLAY_CRS, always_xy=True)
    for row in csv.DictReader(roster.decode().splitlines()):
        eid = row["event_id"]
        r = us[eid]
        if not re.fullmatch("[a-z0-9_]+", eid) or r["time"] != row["catalog_utc"]:
            raise ValueError("Unmatched origin")
        lon, lat = float(r["longitude"]), float(r["latitude"])
        x, y = proj.transform(lon, lat)
        family = row["comparison"]
        events[eid] = dict(
            id=eid,
            label=row["label"],
            utc=r["time"],
            lon=lon,
            lat=lat,
            family="depth" if family == "regional_wave" else family,
            x=x / 40000 + WIDTH / 4 + 0.25,
            y=HEIGHT / 4 - y / 40000 + 0.25,
            modes=[],
        )
    if Counter(e["family"] for e in events.values()) != dict(
        standard=40, component=2, point=4, depth=3
    ):
        raise ValueError("Event family mismatch")
    return events


def sources() -> dict[tuple[str, str], tuple[Path, str]]:
    files = sorted(
        [
            *STORY.glob("grid-sensitivity-v1/**/index.json"),
            *(
                STORY / (name + "-v1/index.json")
                for name in (
                    "grid-alternatives",
                    "grid-scenarios",
                    "grid-bathymetry",
                    "grid-north",
                    "point-grids",
                )
            ),
            STORY / "grid-review-v1/fine.json",
        ]
    )
    blobs = [p.read_bytes() for p in files]
    if len(files) != 14 or sha256(b"".join(blobs)).hexdigest() != INDEX:
        raise ValueError("Review changed pair indexes")
    pairs: dict[tuple[str, str], tuple[Path, str]] = {}
    for f, b in zip(files, blobs, strict=True):
        data = json.loads(b)
        if f.name == "fine.json" or f.parent.name == "point-grids-v1":
            mode, sub = (
                ("fine", "fine-coverage-v1/first")
                if f.name == "fine.json"
                else ("point", "point-grids-v1/first")
            )
            for eid, m in data.items():
                pairs[eid, mode] = (CACHE / sub / f"{eid}.{mode}.bin", m["sha256"])
            continue
        items = (
            data["events"]
            if "events" in data
            else [dict(id=data["event"]["id"], pairs=data["pairs"])]
        )
        sub = ALT if f.parent.name == "grid-alternatives-v1" else STANDARD
        for event in items:
            eid = event["id"]
            for mode, entry in event["pairs"].items():
                pairs[eid, mode] = (CACHE / sub / f"{eid}.{mode}.bin", entry["sha256"])
    if len(pairs) != 208 or sum(p.parent == CACHE / STANDARD for p, _ in pairs.values()) != 154:
        raise ValueError("Unexpected comparison inventory")
    return pairs


def travel(path: Path, pin: str) -> bytes:
    if path.is_symlink():
        raise ValueError("No links")
    a = np.frombuffer(verified(path, pin), dtype=RECORD).reshape(HEIGHT, WIDTH)[::2, ::2]
    state = a["state"]
    good = state == 0
    if not good.any() or state.max() > 7:
        raise ValueError("Unexpected mask")
    channels = [state.tobytes()]
    for k in ("a_seconds", "b_seconds"):
        v = a[k]
        if v.max() > 108000 or v[~good].any():
            raise ValueError("Invalid or withheld travel values")
        # Separate byte planes of first differences to improve compression without rounding.
        delta = np.diff(v.ravel().astype("<u4"), prepend=np.uint32(0)).astype("<u4")
        channels.append(delta.view("u1").reshape(-1, 4).T.tobytes())
    return b"".join(channels)


def save(path: Path, data: bytes) -> None:
    path.write_bytes(gzip.compress(data, compresslevel=4, mtime=0))


def fields(folder: Path) -> None:
    folder.mkdir(parents=True)
    events = catalog()
    if digest(ROOT / "data/raw/gebco/earth_gebco_06m_p.grd") != REFINEMENT_HASH:
        raise ValueError("Changed GEBCO grid")
    for (eid, mode), (path, pin) in sorted(sources().items()):
        if events[eid]["family"] == "depth":
            raise ValueError("Unexpected timing comparison")
        save(folder / path.name, travel(path, pin))
        events[eid]["modes"].append(mode)
    lon, lat = pixel_centres()
    save(
        folder / "coordinates.bin",
        b"".join(
            np.rint(np.nan_to_num(c[::2, ::2]) * 100).astype("<i2").tobytes() for c in (lon, lat)
        ),
    )
    etopo, gebco = load_etopo(ROOT), load_fine()
    if not (
        np.allclose(etopo.lon, gebco.lon, atol=1e-8, rtol=0)
        and np.allclose(etopo.lat, gebco.lat, atol=1e-8, rtol=0)
    ):
        raise ValueError("Unaligned depth grids")
    for e in events.values():
        if e["family"] != "depth":
            if not e["modes"]:
                raise ValueError("No model pair")
            continue
        # A local geographic crop, with no wave source, onset or moved start.
        west, south = round(e["lon"]) - 10, round(e["lat"]) - 7
        col, row = (west + 180) * 30, (south + 90) * 30
        a, b = [g.elevation_m[row : row + 420, col : col + 600][::-1] for g in (etopo, gebco)]
        if a.shape != (420, 600) or b.shape != a.shape:
            raise ValueError("Incomplete region")
        wet = (a < 0) & (b < 0) & np.isfinite(a) & np.isfinite(b)
        status = np.where(wet, 0, np.where((a >= 0) & (b >= 0), 1, 3)).astype("u1")
        raw = status.tobytes() + b"".join(
            np.where(wet, -c, 0).astype("<u2").tobytes() for c in (a, b)
        )
        save(folder / (e["id"] + ".depth.bin"), raw)
        e.update(
            west=west,
            north=south + 14,
            x=(e["lon"] - west) * 30,
            y=(south + 14 - e["lat"]) * 30,
            modes=["depth"],
        )
    ordered = sorted(events.values(), key=lambda e: e["utc"], reverse=True)
    (folder / "events.json").write_text(json.dumps(ordered, ensure_ascii=False, indent=2) + "\n")


def build(out: Path) -> None:
    if out.exists() or out.is_symlink():
        raise FileExistsError("Choose an empty new destination")
    public = out / "public"
    fields(public)
    for name in STATIC + RUNTIME:
        shutil.copyfile(SRC / name, (public if name in STATIC else out) / name)
    manifest = {p.name: digest(p) for p in sorted(public.iterdir())}
    (out / "checksums.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    build(parser.parse_args().out)
