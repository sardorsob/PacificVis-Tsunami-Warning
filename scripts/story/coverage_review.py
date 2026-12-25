"""Verify offline maps and join separate experiment families without changing eligibility."""

import argparse
import csv
import json
from hashlib import sha256
from pathlib import Path
from typing import Any

import numpy as np

from scripts.story.build_grid_bathymetry import inputs
from scripts.story.export_grid_pairs import RECORD, STATE_CODES
from scripts.story.fine_coverage import LOCAL
from scripts.story.fine_relief import FINE_PIN
from scripts.story.retain_travel import STORY, digest

CASES = {"usp000fshy": "tocopilla", "usp000jrsw": "hojancha", "usp000juhz": "haida"}


def verify_payload(blob: bytes, item: dict[str, Any]) -> None:
    if len(blob) != 1720 * 850 * 14 or sha256(blob).hexdigest() != item["sha256"]:
        raise ValueError("Altered map")
    records = np.frombuffer(blob, dtype=RECORD)
    counts = np.bincount(records["state"], minlength=8)
    if len(counts) != 8 or any(
        counts[v] != item["coverage"]["display_" + k] for k, v in STATE_CODES.items()
    ):
        raise ValueError("Map mask changed")
    valid = records["state"] == STATE_CODES["valid"]
    for field in ("flags", "a_depth_m", "b_depth_m", "a_seconds", "b_seconds"):
        if np.any(records[field][~valid]):
            raise ValueError("Exposed withheld data")
    a, b = (records[k][valid].astype(np.int64) for k in ("a_seconds", "b_seconds"))
    if (
        max(a.max(), b.max()) > 108000
        or np.max(abs(a - b)) > 3600
        or any(np.any(records[k][valid] == 0) for k in ("a_depth_m", "b_depth_m"))
    ):
        raise ValueError("Invalid horizon, gap or depth")


def review(folder: Path, out: Path) -> None:
    inv = STORY / "grid-inventory-v1"
    if (
        digest(inv / "events.csv")
        != json.loads((inv / "inventory.json").read_text())["tables_sha256"]["events.csv"]
    ):
        raise ValueError("Inventory changed")
    baseline = list(csv.DictReader((inv / "events.csv").read_text().splitlines()))
    cases, fields = inputs()
    fine: dict[str, Any] = {}
    for eid, case in sorted(cases.items()):
        item = json.loads((folder / f"{eid}.json").read_text())
        meta = item["fields"]
        if (
            item["id"] != eid
            or item["origin_utc"] != case.event["origin_time_utc"]
            or item["gebco2_manifest"] != FINE_PIN
            or any(meta[k]["sha256"] != fields[eid, k][1] for k in ("etopo", "gebco"))
            or any(
                meta["etopo"]["seed"][k] != meta["gebco2"]["seed"][k]
                for k in ("row", "col", "latitude", "longitude")
            )
            or item["coverage"]["both_finite_count"] != 42445
        ):
            raise ValueError(f"Fine source mismatch {eid}")
        verify_payload((folder / f"{eid}.fine.bin").read_bytes(), item)
        fine[eid] = item
    previous = STORY / "grid-alternatives-v1/coverage.csv"
    means = {eid: item["coverage"]["absolute_mean_min"] for eid, item in fine.items()}
    for r in csv.DictReader(previous.read_text().splitlines()):
        if r["pair"] == "fine":
            means[r["event_id"]] = float(r["absolute_mean_min"])
    if (
        len(means) != 40
        or set(means) != {r["event_id"] for r in baseline if r["standard_pairs"]}
        or set(CASES) != {r["event_id"] for r in baseline if r["any_calculation"] == "false"}
    ):
        raise ValueError("Invalid event partition")
    rows: list[dict[str, Any]] = []
    for r in baseline:
        eid = r["event_id"]
        case = CASES.get(eid)
        passes: list[int] = []
        if case:
            for suffix in ("", "-product", "-time"):
                file = STORY / f"sift-wave-v1/{case}{suffix}.json"
                model = json.loads(file.read_text())
                if model["case"] != case or len(model["comparisons"]) != 3:
                    raise ValueError("Pilot mismatch")
                passes.append(
                    sum(
                        v["status"] == "within pilot tolerances"
                        for v in model["comparisons"].values()
                    )
                )
        rows.append(
            dict(
                event_id=eid,
                label=r["label"],
                catalog_utc=r["origin_utc"],
                playback=r["playback"],
                standard_count=len(r["standard_pairs"].split(";")) if r["standard_pairs"] else 0,
                interactive=r["local_compare"],
                fine_mean_abs_min=means.get(eid, "not_in_40"),
                fine_display="local" if eid in means else "not_in_40",
                other_local=r["local_alternatives"] or "none",
                offline_point=r["offline_contrasts"] or "none",
                offshore_pilot=case or "none",
                passing_probes_resolution_product_time_of_3=";".join(map(str, passes)) or "not_run",
                validation="no_independent_arrival_validation",
                release="withheld",
            )
        )
    out.mkdir(parents=True, exist_ok=True)
    with (out / "events.csv").open("x", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    with (out / "fine.json").open("x") as handle:
        handle.write(json.dumps(fine, indent=2, sort_keys=True, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=LOCAL / "first")
    parser.add_argument("--out", type=Path, default=STORY / "grid-review-v1")
    options = parser.parse_args()
    review(options.folder, options.out)
