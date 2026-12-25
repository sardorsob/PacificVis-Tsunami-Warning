"""Verify retained point maps and update local availability without changing eligibility."""

import argparse
import csv
import json
from pathlib import Path

from scripts.story.coverage_review import verify_payload
from scripts.story.point_grids import EVENTS, LOCAL
from scripts.story.retain_travel import STORY
from scripts.story.sift_wave import check_pin

OUT = STORY / "point-grids-v1"
INDEX = "6ae465d0a199aa8a794d754ea6a88ee8195df6e16c3310d1469cebf383b9e06f"


def review(folder: Path, out: Path) -> None:
    baseline = STORY / "grid-review-v1/events.csv"
    check_pin(baseline, "a2ce7d2dd64b428b21c14849d14b29035a10ec00265e4aee432565c43fdd60b1")
    check_pin(folder / "index.json", INDEX)
    index = json.loads((folder / "index.json").read_bytes())
    rows = list(csv.DictReader(baseline.read_text().splitlines()))
    for row in rows:
        eid = row["event_id"]
        row["point_only"] = "none"
        if eid not in EVENTS:
            continue
        meta = index[eid]
        if row["interactive"] != "false" or row["catalog_utc"] != meta["origin_utc"]:
            raise ValueError("Unexpected baseline eligibility or origin")
        coverage = {"display_" + key: value for key, value in meta["counts"].items()}
        verify_payload(
            (folder / f"{eid}.point.bin").read_bytes(),
            dict(sha256=meta["sha256"], coverage=coverage),
        )
        row["point_only"] = eid + "/gebco2_minus_etopo2"
        row["interactive"] = "true"
        others = [c for c in row["offline_point"].split(";") if c != row["point_only"]]
        row["offline_point"] = ";".join(others) or "none"
    if sum(r["interactive"] == "true" for r in rows) != 46:
        raise ValueError("Unexpected event count")
    out.mkdir(exist_ok=True, parents=True)
    with (out / "events.csv").open("x", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=LOCAL / "first")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    review(args.folder, args.out)
