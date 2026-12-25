"""Account for interactive families and audit local-only regional wave payloads."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from scripts.story.regional_export import VARIANTS
from scripts.story.regional_wave import BASE, CASES, IDS, OUT
from scripts.story.retain_travel import STORY, digest
from scripts.story.sift_wave import check_pin

PIN = "d8531cb89574df589ca53a09a88f444e0b402917dba96e819d9aadf321e48b0f"
PRIOR = "0bed8a48aa1330ec0e6f5d226e49489fadc3e31d18ceaa5b516c855539aafedc"


def verify(folder: Path, out: Path) -> None:
    check_pin(folder / "index.json", PIN)
    index = json.loads((folder / "index.json").read_bytes())
    previous = STORY / "point-grids-v1/events.csv"
    check_pin(previous, PRIOR)
    with previous.open() as f:
        rows = list(csv.DictReader(f))
    if {r["event_id"] for r in rows if r["interactive"] == "false"} != set(index):
        raise ValueError("Regional cohort overlaps prior coverage")
    hashes: dict[str, str] = {}
    for row in rows:
        eid = row["event_id"]
        if eid not in index:
            row["comparison"] = (
                "standard"
                if int(row["standard_count"])
                else ("point" if row["point_only"] != "none" else "component")
            )
            continue
        case = row["offshore_pilot"]
        if IDS[case] != eid or row["standard_count"] != "0":
            raise ValueError("Unexpected promotion")
        item = index[eid]
        path = folder / f"{eid}.bin"
        check_pin(path, item["sha256"])
        pixels = np.fromfile(path, dtype=[("a", "<f4"), ("b", "<f4"), ("flag", "u1")])
        frames = pixels.reshape(CASES[case][2] // 5, item["height"], item["width"])
        flags = frames["flag"]
        wet = (flags == 1) | (flags == 2)
        if (
            not np.all(wet == wet[0])
            or wet[0].sum() != item["valid"]
            or (flags == 2).sum() != item["step_caution"]
            or np.any(flags > 3)
            or not all(
                np.isfinite(frames[k]).all() and not frames[k][~wet].any() for k in ("a", "b")
            )
        ):
            raise ValueError("Invalid model field or support")
        row["interactive"] = "true"
        row["comparison"] = "regional_wave"
        for v in VARIANTS:
            for ext in ("csv", "json"):
                p = OUT / f"{case}-{v}.{ext}"
                hashes[p.name] = digest(p)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "events.csv").open("x", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    with (out / "audit.json").open("x") as f:
        json.dump(
            dict(point_inventory=PRIOR, index=PIN, models=hashes, release="withheld"),
            f,
            indent=2,
            sort_keys=True,
        )
        f.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=BASE / "paired")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    verify(args.folder, args.out)
