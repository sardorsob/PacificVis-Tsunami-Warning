"""Reproduce the frozen scientific hold ledger. This tool cannot issue a release."""

import argparse
import csv
import json
from pathlib import Path

from scripts.story.preview_tsusy import verified
from scripts.story.screen_tsusy import ROOT, STORY

REVIEW = STORY / "tsusy-validation-v1"
PINS = {
    "sources": "e5404d0462f2224f7fe638ed8d3f94646089c111d862bcbd6f2d9f8b7bb48a5c",
    "encoding": "a51a63e533eead1eee231b5b9dc81e479f587ca456aed9f7fae8fe4fbadce2a9",
    "timing": "25eeb3dfe4f30fb380be9ebe924442891927b9b6b6090c2b9896165b69d9e311",
    "pixels": "7fd96d137463ed7d1a4fe4e9be393ac7648b9e9a4c97a99ea2c7c4756bd7cdc2",
}
RELEASE = ROOT / "artifacts/releases/story-reported-times-v1.json"
RELEASE_SHA = "98039d41d8274dd30683da9da5c2593a48b02d798f6aec2aa25307f799f651df"
type Row = dict[str, str]


def assess(review: Path) -> list[Row]:
    """Join only reviewed evidence. A different release or dataset requires fresh review."""
    policy = json.loads(verified(RELEASE, RELEASE_SHA))
    if policy["decision"] != "D-032" or "model_output_display" not in policy["prohibited_uses"]:
        raise ValueError("unreviewed release boundary")
    tables: dict[str, list[Row]] = {}
    for name, pin in PINS.items():
        data = verified(review / f"{name}.csv", pin)
        tables[name] = [
            r
            for r in csv.DictReader(data.decode().splitlines())
            if r.get("stratum", "all") == "all"
        ]

    rows: list[Row] = []
    for s, e, t, p in zip(*tables.values(), strict=True):
        eid = s["event_id"]
        if (
            any(r["event_id"] != eid for r in (e, t, p))
            or s["grid_sha256"] != p["grid_sha256"]
            or s["positive_count"] != e["positive_count"]
            or s["isolated_zero_count"] != p["native_isolated_zero_cells"]
        ):
            raise ValueError(f"evidence mismatch for {eid}")
        rows.append(
            dict(
                event_id=eid,
                grid_sha256=s["grid_sha256"],
                source_disposition=s["source_disposition"],
                nearest_cell_state=s["nearest_cell_state"],
                isolated_zero_count=s["isolated_zero_count"],
                isolated_zero_pixels_land_partial=p["isolated_zero_pixels_land_partial"],
                compatible_float32_seconds=e["compatible_float32_seconds"],
                positive_count=e["positive_count"],
                seed_status=t["seed_status"],
                paired_n=t["paired_n"],
                conditional_signed_median_min=t["signed_median_min"],
                conditional_abs_p90_min=t["abs_p90_min"],
                unit="hours_hypothesis",
                time_zero="unknown",
                arrival_criterion="unknown",
                mask_and_datum="unverified",
                historical_fidelity="not_established",
                redistribution="unconfirmed",
                release="D-032_prohibits_model_display",
                atlas_admission="hold",
            )
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", type=Path, default=REVIEW)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = assess(args.review)
    with args.output.open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
