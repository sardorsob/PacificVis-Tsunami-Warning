"""Rebuild reviewed educational comparisons without modifying the research dataset."""

import gzip
import json
from hashlib import sha256
from pathlib import Path
from typing import Any

import numpy as np
from pyproj import Transformer

from analysis.story.atlas import DISPLAY_CRS
from analysis.story.historical_relief import load_etopo
from scripts.story.export_grid_pairs import Mask, Sample, encode, screen
from scripts.story.fine_relief import load_fine
from scripts.story.modern_catalog import CACHE, ROOT, catalog
from scripts.story.modern_reports import verify_reports
from scripts.story.preview_tsusy import HEIGHT, WIDTH, pixel_centres
from scripts.story.railway_atlas import save, travel
from scripts.story.retain_travel import digest

ORIGINAL = "bc4b4fdfa9ae61e4a219ffa66773cd72263c3ec0e3e7acb2c558a19998c60ad9"
ATLAS = ROOT / "app/atlas"
REPORT = ROOT / "artifacts/eda/story/modern-v1"
PAIRS = {
    "product": ("native", "gebco"),
    "scale": ("native", "scale"),
    "source": ("native", "north"),
    "bathymetry": ("scale", "gebco"),
    "fine": ("native", "fine"),
}
PROJECT = Transformer.from_crs("EPSG:4326", DISPLAY_CRS, always_xy=True)
type Entry = dict[str, Any]


def original() -> Entry:
    data = json.loads((ATLAS / "screened.json").read_text())
    events = [e for e in data["events"] if e["utc"] < "2019"]
    names = [f"{e['id']}.{m}.bin" for e in events for m in e["modes"]]
    pins = {name: data["pins"][name] for name in names}
    base = dict(events=events, pins=pins)
    if sha256(json.dumps(base, ensure_ascii=False).encode()).hexdigest() != ORIGINAL:
        raise ValueError("Historical snapshot changed")
    return base


def depth_maps(events: list[Entry], folder: Path) -> None:
    a, b = load_etopo(ROOT), load_fine()
    if not (
        np.allclose(a.lon, b.lon, atol=1e-8, rtol=0)
        and np.allclose(a.lat, b.lat, atol=1e-8, rtol=0)
    ):
        raise ValueError("Depth registration mismatch")
    for e in events:
        west, south = round(e["lon"]) - 10, round(e["lat"]) - 7
        col, row = (west + 180) * 30, (south + 90) * 30
        x, y = [g.elevation_m[row : row + 420, col : col + 600][::-1] for g in (a, b)]
        wet = (x < 0) & (y < 0) & np.isfinite(x) & np.isfinite(y)
        if x.shape != (420, 600) or not wet.any():
            raise ValueError("Unsupported depth crop")
        status = np.where(wet, 0, np.where((x >= 0) & (y >= 0), 1, 3)).astype("u1")
        raw = status.tobytes() + b"".join(
            np.where(wet, -v, 0).astype("<u2").tobytes() for v in (x, y)
        )
        save(folder / (e["id"] + ".depth.bin"), raw)
        e.update(west=west, north=south + 14, modes=["depth"], family="depth")


def pairs(e: Entry, receipts: dict[str, Entry], outside: Mask, folder: Path) -> None:
    eid = e["id"]
    samples: dict[str, Sample] = {}
    for name in ("native", "north", "gebco", "fine", "scale"):
        record = receipts[name]
        path = CACHE / f"{eid}-{name}.npz"
        if record["seed"] is None:
            if path.exists() or not record["reason"]:
                raise ValueError("Inconsistent rejected field")
            continue
        if digest(path) != record["sha256"]:
            raise ValueError(f"Changed field {path.name}")
        with np.load(path, allow_pickle=False) as data:
            if not np.array_equal(data["seed"], record["seed"]):
                raise ValueError("Changed seed")
            samples[name] = Sample(data["seconds"], data["depth"], data["state"])
    if not {"native", "gebco"} <= samples.keys():
        return
    if "fine" in samples and receipts["native"]["seed"] != receipts["fine"]["seed"]:
        raise ValueError("Different fine seeds")
    for mode, (left, right) in PAIRS.items():
        if not {left, right} <= samples.keys():
            continue
        a, b = samples[left], samples[right]
        state, _ = screen(a, b, samples["gebco"], outside, native=samples["native"])
        raw = encode(a.seconds, b.seconds, a.depth, b.depth, state).tobytes()
        path = CACHE / f"{eid}.{mode}.bin"
        path.write_bytes(raw)
        save(folder / path.name, travel(path, sha256(raw).hexdigest()))
        e["modes"].append(mode)


def build() -> None:
    verify_reports()
    base = original()
    folder = CACHE / "maps"
    folder.mkdir(exist_ok=True)
    labels = json.loads((REPORT / "places.json").read_text())
    lon, lat = pixel_centres()
    outside = ~(np.isfinite(lon) & np.isfinite(lat))
    receipts: dict[str, dict[str, Entry]] = {}
    for line in (REPORT / "fields.jsonl").read_text().splitlines():
        rec = json.loads(line)
        grids = receipts.setdefault(rec["event"], {})
        if rec["grid"] in grids:
            raise ValueError("Duplicate field receipt")
        if rec["grid"] == "coastal":
            if rec["seed"] is not None or (CACHE / f"{rec['event']}-coastal.npz").exists():
                raise ValueError("Review unexpected coastal alternative")
        elif rec["grid"] not in {"native", "scale", "fine", "north", "gebco"}:
            raise ValueError("Unknown field")
        grids[rec["grid"]] = rec
    depths: list[Entry] = []
    for row in catalog():
        eid = row["id"]
        x, y = PROJECT.transform(float(row["longitude"]), float(row["latitude"]))
        e: Entry = dict(
            id=eid,
            label=labels.pop(row["noaa"]),
            utc=row["time"],
            lon=float(row["longitude"]),
            lat=float(row["latitude"]),
            family="standard",
            x=x / 40000 + WIDTH / 4 + 0.25,
            y=HEIGHT / 4 - y / 40000 + 0.25,
            modes=[],
            legacy=False,
            noaa=int(row["noaa"]),
            magnitude=float(row["mag"]),
            reports=int(row["reports"]),
        )
        pairs(e, receipts.pop(eid), outside, folder)
        if not e["modes"]:
            depths.append(e)
        base["events"].append(e)
        print(eid, e["modes"], flush=True)
    if labels or receipts:
        raise ValueError("Unmatched records")
    depth_maps(depths, folder)
    for e in base["events"]:
        if "noaa" not in e:
            continue
        for mode in e["modes"]:
            name = f"{e['id']}.{mode}.bin"
            base["pins"][name] = sha256(gzip.decompress((folder / name).read_bytes())).hexdigest()
    expected = {
        key
        for key in base["pins"]
        if key.split(".")[0] in {e["id"] for e in base["events"] if "noaa" in e}
    }
    if expected != {path.name for path in folder.glob("*.bin")}:
        raise ValueError("Unexpected or missing extension map")
    (CACHE / "screened.json").write_text(json.dumps(base, ensure_ascii=False))


if __name__ == "__main__":
    build()
