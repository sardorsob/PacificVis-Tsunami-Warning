"""Independent earthquake-only 2′ diagnostics. Never populate a standard comparison."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

import numpy as np

from analysis.story.bathymetry import load_bathymetry, source_cell
from analysis.story.grid_scale import WET
from analysis.story.historical_relief import load_etopo
from scripts.story.build_grid_bathymetry import read_field
from scripts.story.export_grid_pairs import (
    STATE_CODES,
    VALID,
    Sample,
    encode,
    sample_display,
    screen,
)
from scripts.story.fine_relief import load_fine
from scripts.story.grid_scenarios import _states  # pyright: ignore[reportPrivateUsage]
from scripts.story.preview_tsusy import pixel_centres, verified
from scripts.story.recovery_support import BASE, catalog
from scripts.story.retain_travel import ROOT, STORY
from scripts.story.torres_depth_test import source_component

PIN = "7718e6ec63206c87ce926d53f91250f25a224c27f5ce8ecde1c9fb5134acd7f3"
DRY_START = {"official20010623203314130_33", "usp000gs2d"}
EVENTS = DRY_START | {"usp0008rpa", "usp000h2g9"}
LOCAL = ROOT / "data/interim/point-grids-v1"


def export(out: Path) -> None:
    if not out.resolve().is_relative_to(LOCAL) or out.exists():
        raise ValueError("Use a fresh point-grid directory")
    receipt = json.loads(verified(STORY / "recovery-support-v1/support.json", PIN))
    sources = catalog()
    lon, lat = pixel_centres()
    outside = ~(np.isfinite(lon) & np.isfinite(lat))
    grids = {"etopo2": load_etopo(ROOT), "gebco2": load_fine(), "gebco6": load_bathymetry(ROOT, 6)}
    coarse = grids["gebco6"]
    # Corroborate receiver support only. No coarse travel time at a dry source.
    connected = source_component(coarse.elevation_m, source_cell(coarse, -160, 0))
    water = sample_display(
        coarse, np.where(connected, 0.0, np.inf), _states(coarse), lon, lat
    ).state
    index = {}
    out.mkdir(parents=True)
    for eid in sorted(EVENTS):
        x, y, origin = sources[eid]
        record = receipt["experiments"][eid]
        if (x, y, origin) != (record["longitude"], record["latitude"], record["origin_utc"]):
            raise ValueError("Changed earthquake identity")
        samples: dict[str, Sample] = {}
        seeds: dict[str, tuple[int, int]] = {}
        for key, g in grids.items():
            src = receipt["sources"][key][eid]
            if key == "gebco6" and eid in DRY_START:
                if src["state"] != "dry" or key in record["fields"]:
                    raise ValueError("Unexpected native source")
                continue
            cell = source_cell(g, x, y)
            if not src["pacific"] or list(cell) != src["cell"]:
                raise ValueError("Source moved or disconnected")
            seeds[key] = cell
            states = _states(g)
            meta = record["fields"][key]
            field = read_field(
                (BASE / "first" / f"{eid}-{key}.npy", meta["sha256"], meta["reachable_cells"]),
                states == WET,
                cell,
            )
            samples[key] = sample_display(g, field, states, lon, lat)
            del field
        if seeds["etopo2"] != seeds["gebco2"]:
            raise ValueError("Different fine starts")
        a, b = samples["etopo2"], samples["gebco2"]
        if eid in DRY_START:
            state, _ = screen(a, b, b, outside)
            held = (state == VALID) & (water != VALID)
            state[held] = water[held]
        else:
            state, _ = screen(a, b, samples["gebco6"], outside)
        if not (state == VALID).any() or np.any((state == VALID) & (water != VALID)):
            raise ValueError("Unsupported display")
        payload = encode(a.seconds, b.seconds, a.depth, b.depth, state).tobytes()
        (out / f"{eid}.point.bin").write_bytes(payload)
        index[eid] = dict(
            id=eid,
            origin_utc=origin,
            longitude=x,
            latitude=y,
            seeds=seeds,
            native_check="dry source, receiver water only" if eid in DRY_START else "required",
            support_sha256=PIN,
            sha256=sha256(payload).hexdigest(),
            release="withheld",
            counts={name: int((state == code).sum()) for name, code in STATE_CODES.items()},
        )
    (out / "index.json").write_text(json.dumps(index, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=LOCAL / "first")
    export(parser.parse_args().out)
