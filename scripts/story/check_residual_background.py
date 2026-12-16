"""Describe serial six-hour residual blocks against a fixed seven-day background."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from math import isclose
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts.story.audit_pacific_alternates import (  # noqa: E402
    QC_SHA256,
    RECORD_QC,
    csv_rows,
    verify_receipt,
)
from scripts.story.audit_pacific_residuals import (  # noqa: E402
    BLOCK,
    Product,
    parse_product,
    residual_window,
    write_table,
)
from scripts.story.screen_pacific_observations import Record, Row, checked_bytes, utc  # noqa: E402

OUTPUT = Path("artifacts/eda/story/pacific-evidence-v1")
RECEIPTS = OUTPUT / "background-receipts.csv"
RAW = Path("data/raw/pacific-evidence-v1")
ORIGINAL = Path("artifacts/eda/story/pacific-observations-v1/residual-windows.csv")
ORIGINAL_SHA = "426e64b1c6e21df147fee2bbcf24a724b63346c30c5ee9f46e9bc9ce71336fd3"
CHINIAK_EVENT = "us2000cmy3"
CHINIAK_ORIGIN = "2018-01-23T09:31:40.890Z"
CHINIAK_STATIONS = ("9435380", "9437540", "9440581", "9440910", "9441102", "9442396", "9443090")
PRE_BLOCKS = 28
REQUIRED_PRE = 24
POST_BLOCKS = 5
PRODUCTS = ("water_level", "predictions")
LIMITATION = (
    "Serial blocks, not independent replicates. Empirical range, not a prediction interval; "
    "water level minus tidal predictions is not an onset or causal attribution."
)


def flagged_diagnostic(payload: bytes, station: str) -> Product:
    """Sensitivity only: additionally permit verified rows with explicit numeric flags."""
    body: Record = json.loads(payload)
    if "data" in body:
        native: list[Record] = body["data"]
        for item in native:
            flags: str = str(item.get("f", ""))
            if (
                item.get("q") == "v"
                and re.fullmatch(r"[0-9]+(?:,[0-9]+){3}", flags)
                and any(int(flag) for flag in flags.split(","))
            ):
                item["f"] = "0,0,0,0"
    return parse_product(json.dumps(body).encode("utf-8"), station, "water_level")


def background_stats(pre: list[Row]) -> Row:
    """Gate descriptive centers and extrema on 24 supported serial pre blocks."""
    if len(pre) != PRE_BLOCKS:
        raise ValueError("Expected 28 ordered pre-event blocks")
    supported = [row for row in pre if row["support_pass"] is True]
    good_run = bad_run = longest_good = longest_bad = 0
    for row in pre:
        passed = row["support_pass"] is True
        good_run = good_run + 1 if passed else 0
        bad_run = bad_run + 1 if not passed else 0
        longest_good = max(longest_good, good_run)
        longest_bad = max(longest_bad, bad_run)
    eligible = len(supported) >= REQUIRED_PRE
    result: Row = dict(
        expected_pre_blocks=PRE_BLOCKS,
        required_pre_blocks=REQUIRED_PRE,
        passing_pre_blocks=len(supported),
        background_eligible=eligible,
        longest_pre_supported_run_blocks=longest_good,
        longest_pre_unsupported_run_blocks=longest_bad,
    )
    for field in ("median", "mad"):
        values = [float(str(row[f"residual_{field}_m"])) for row in supported]
        result.update(
            {
                f"pre_{field}_center_m": float(np.median(values)) if eligible else None,
                f"pre_{field}_minimum_m": min(values) if eligible else None,
                f"pre_{field}_maximum_m": max(values) if eligible else None,
            }
        )
    return result


def compare_to_background(post: Row, background: Row) -> Row:
    """Report location within the empirical pre range, without hypothesis tests."""
    allowed = post["support_pass"] is True and background["background_eligible"] is True
    result: Row = {}
    for field in ("median", "mad"):
        delta = None
        relative = "held"
        if allowed:
            value = float(str(post[f"residual_{field}_m"]))
            center = float(str(background[f"pre_{field}_center_m"]))
            low = float(str(background[f"pre_{field}_minimum_m"]))
            high = float(str(background[f"pre_{field}_maximum_m"]))
            delta = value - center
            # Suppress binary subtraction noise far below product precision (metres).
            relative = (
                "below" if value < low - 1e-12 else "above" if value > high + 1e-12 else "within"
            )
        result[f"{field}_vs_pre_range"] = relative
        result[f"{field}_minus_pre_center_m"] = delta
    return result


def prior_comparison(metrics: Row, prior: dict[str, str] | None) -> Row:
    """Compare the strict overlap on the same block and surface receipt drift."""
    differing: list[str] = []
    if prior is not None:
        for field, actual in metrics.items():
            previous = prior[field]
            if isinstance(actual, float):
                matches = bool(previous) and isclose(
                    actual, float(previous), rel_tol=0, abs_tol=1e-12
                )
            else:
                matches = previous == ("" if actual is None else str(actual))
            if not matches:
                differing.append(field)
    return dict(
        prior_strict_overlap_status=(
            "not_applicable"
            if prior is None
            else "metrics_differ"
            if differing
            else "identical_metrics"
        ),
        prior_strict_differing_fields=";".join(differing),
        prior_strict_matched_slots=prior["matched_slots"] if prior else None,
        prior_strict_residual_median_m=prior["residual_median_m"] if prior else None,
        prior_strict_residual_mad_m=prior["residual_mad_m"] if prior else None,
    )


def load_receipt(
    root: Path,
    receipt: dict[str, str],
    start: datetime,
    stop: datetime,
) -> tuple[Product, bytes | None]:
    """Validate the extension request and return hash-verified source bytes."""
    event, station, product = (receipt[name] for name in ("event_id", "station_id", "product"))
    relative = RAW / event / station / f"{product}.json"
    status = verify_receipt(receipt, relative, start, stop)
    if product == "predictions" and parse_qs(urlsplit(receipt["url"]).query).get("interval") != [
        "6"
    ]:
        raise ValueError(f"Expected six-minute prediction interval: {event}/{station}")
    payload = None
    if receipt["path"] or receipt["sha256"]:
        payload = checked_bytes(root, str(relative), receipt["sha256"])
    if status != 200:
        return Product({}, 0, "http_unavailable", f"HTTP {status}", "receipt_only"), None
    if payload is None or receipt["path"] != str(relative):
        raise ValueError(f"Missing verified HTTP 200 bytes: {relative}")
    return parse_product(payload, station, product), payload


def run(root: Path, output: Path) -> None:
    """Summarize the frozen 14 pairs, without reading or writing other cohorts."""
    if any((output / name).exists() for name in ("background.csv", "blocks.csv")):
        raise ValueError("Both background outputs must be new")
    targets = {
        (r["event_id"], r["station_id"]): (utc(r["window_start_utc"]) + BLOCK, "original_seven")
        for r in csv_rows(checked_bytes(root, str(RECORD_QC), QC_SHA256))
        if r["app_metrics_match"] == "False"
    }
    if len(targets) != 7 or len(set(CHINIAK_STATIONS)) != 7:
        raise ValueError("Expected two frozen seven-pair cohorts")
    prior_rows = csv_rows(checked_bytes(root, str(ORIGINAL), ORIGINAL_SHA))
    prior_by_key = {
        (r["event_id"], r["station_id"], int(r["block_start_hour"])): r for r in prior_rows
    }
    expected_prior = {(e, s, h) for e, s in targets for h in range(-6, 30, 6)}
    if len(prior_rows) != len(expected_prior) or prior_by_key.keys() != expected_prior:
        raise ValueError("Unexpected original strict block denominator")
    targets.update(
        {
            (CHINIAK_EVENT, station): (utc(CHINIAK_ORIGIN), "chiniak_registry_lead")
            for station in CHINIAK_STATIONS
        }
    )
    receipts = csv_rows((root / RECEIPTS).read_bytes())
    by_key = {(r["event_id"], r["station_id"], r["product"]): r for r in receipts}
    expected = {(e, s, p) for e, s in targets for p in PRODUCTS}
    if len(receipts) != len(expected) or by_key.keys() != expected:
        raise ValueError("Expected both product receipts for exactly the fourteen frozen pairs")
    backgrounds: list[Row] = []
    blocks: list[Row] = []
    for (event, station), (origin, cohort) in targets.items():
        start, stop = origin - PRE_BLOCKS * BLOCK, origin + POST_BLOCKS * BLOCK
        observed_receipt = by_key[event, station, "water_level"]
        predicted_receipt = by_key[event, station, "predictions"]
        observed, observed_payload = load_receipt(root, observed_receipt, start, stop)
        predicted, _ = load_receipt(root, predicted_receipt, start, stop)
        diagnostic = flagged_diagnostic(observed_payload, station) if observed_payload else observed
        strict_all = [
            residual_window(observed, predicted, start + i * BLOCK, start + (i + 1) * BLOCK)
            for i in range(PRE_BLOCKS + POST_BLOCKS)
        ]
        extra_all = [
            residual_window(diagnostic, predicted, start + i * BLOCK, start + (i + 1) * BLOCK)
            for i in range(PRE_BLOCKS + POST_BLOCKS)
        ]
        for label, metrics in (
            ("clear_verified", strict_all),
            ("verified_flagged_diagnostic", extra_all),
        ):
            background = background_stats(metrics[:PRE_BLOCKS])
            window_rows: list[Row] = []
            for i, (window, strict) in enumerate(zip(metrics, strict_all, strict=True)):
                hours = (i - PRE_BLOCKS) * 6
                previous = (
                    prior_by_key.get((event, station, hours)) if label == "clear_verified" else None
                )
                begin, end = start + i * BLOCK, start + (i + 1) * BLOCK
                if previous and (
                    utc(previous["window_start_utc"]),
                    utc(previous["window_stop_utc_exclusive"]),
                ) != (begin, end):
                    raise ValueError(
                        f"Original strict UTC interval does not match: {event}/{station}"
                    )
                post = hours >= 0
                comparison = (
                    compare_to_background(window, background)
                    if post
                    else {
                        "median_vs_pre_range": "pre_block",
                        "median_minus_pre_center_m": None,
                        "mad_vs_pre_range": "pre_block",
                        "mad_minus_pre_center_m": None,
                    }
                )
                extra = int(str(window["matched_slots"])) - int(str(strict["matched_slots"]))
                if extra < 0:
                    raise ValueError("Flag sensitivity unexpectedly lost strict matches")
                window_rows.append(
                    dict(
                        event_id=event,
                        station_id=station,
                        cohort=cohort,
                        policy=label,
                        block_start_hour=hours,
                        block_stop_hour=hours + 6,
                        window_start_utc=begin.isoformat(),
                        window_stop_utc_exclusive=end.isoformat(),
                        clear_observation_flagged_rows=strict["observation_flagged_rows"],
                        added_matched_slots_vs_clear=extra,
                        **window,
                        **comparison,
                        **prior_comparison(window, previous),
                    )
                )
            blocks.extend(window_rows)
            post_rows = window_rows[PRE_BLOCKS:]
            backgrounds.append(
                dict(
                    event_id=event,
                    station_id=station,
                    cohort=cohort,
                    policy=label,
                    origin_utc=origin.isoformat(),
                    observation_state=observed.state,
                    prediction_state=predicted.state,
                    observation_message=observed.message,
                    prediction_message=predicted.message,
                    observation_sha256=observed_receipt["sha256"],
                    prediction_sha256=predicted_receipt["sha256"],
                    observation_invalid_timestamp_rows=observed.invalid_timestamps,
                    prediction_invalid_timestamp_rows=predicted.invalid_timestamps,
                    **background,
                    passing_post_blocks=sum(w["support_pass"] is True for w in post_rows),
                    post_median_below_pre_range=sum(
                        w["median_vs_pre_range"] == "below" for w in post_rows
                    ),
                    post_median_above_pre_range=sum(
                        w["median_vs_pre_range"] == "above" for w in post_rows
                    ),
                    post_mad_below_pre_range=sum(
                        w["mad_vs_pre_range"] == "below" for w in post_rows
                    ),
                    post_mad_above_pre_range=sum(
                        w["mad_vs_pre_range"] == "above" for w in post_rows
                    ),
                    original_overlap_identical_blocks=sum(
                        w["prior_strict_overlap_status"] == "identical_metrics" for w in window_rows
                    ),
                    original_overlap_different_blocks=sum(
                        w["prior_strict_overlap_status"] == "metrics_differ" for w in window_rows
                    ),
                    limitation=LIMITATION,
                )
            )
    output.mkdir(parents=True, exist_ok=True)
    write_table(output / "background.csv", backgrounds)
    write_table(output / "blocks.csv", blocks)


def main() -> None:
    """Audit only saved receipts, with no provider requests."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=ROOT)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    run(args.source_root, args.output_dir)


if __name__ == "__main__":
    main()
