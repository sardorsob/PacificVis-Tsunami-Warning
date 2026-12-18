"""Summarize exact CO-OPS water level minus tide predictions, not onsets."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import isfinite
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts.story.audit_pacific_alternates import (  # noqa: E402
    QC_SHA256,
    RAW,
    RECEIPTS,
    RECORD_QC,
    csv_rows,
    verify_receipt,
)
from scripts.story.screen_pacific_observations import Record, Row, checked_bytes, utc  # noqa: E402

PREDICTION_RECEIPTS = RECEIPTS.with_name("prediction-receipts.csv")
STEP = timedelta(minutes=6)
BLOCK = timedelta(hours=6)
MIN_PAIRED = 54
LIMITATION = (
    "Observed level minus provider tidal prediction, MLLW m. "
    "May include non-tsunami residuals and prediction error; no onset or causal attribution."
)


@dataclass(frozen=True)
class Sample:
    """One untouched provider timestamp's numeric and flag state."""

    value_m: float | None
    pass_flags: bool


@dataclass(frozen=True)
class Product:
    """UTC rows including duplicates, and response identity/status evidence."""

    samples: dict[datetime, list[Sample]]
    invalid_timestamps: int
    state: str
    message: str
    identity: str


def parse_product(payload: bytes, station: str, product: str) -> Product:
    """Parse six-minute GMT data, preserving duplicate and off-grid rows."""
    if product not in {"water_level", "predictions"}:
        raise ValueError(f"Unexpected product: {product}")
    body: Record = json.loads(payload)
    if "error" in body:
        return Product({}, 0, "provider_error", str(body["error"]["message"]), "receipt_only")
    metadata: Record | None = body.get("metadata")
    if (product == "water_level" or metadata is not None) and (
        metadata is None or str(metadata.get("id")) != station
    ):
        raise ValueError(f"Payload station does not match receipt: {station}")
    native: list[Record] = body["data" if product == "water_level" else "predictions"]
    samples: dict[datetime, list[Sample]] = defaultdict(list)
    invalid = 0
    for item in native:
        stamp = str(item.get("t", ""))
        try:
            if len(stamp) < 16:
                raise ValueError("Missing UTC clock")
            time = datetime.fromisoformat(stamp)
            time = utc(time.isoformat()) if time.tzinfo else time.replace(tzinfo=UTC)
        except ValueError:
            invalid += 1
            continue
        try:
            value = float(str(item.get("v", "")))
        except ValueError:
            value = float("nan")
        pass_flags = product == "predictions" or (
            item.get("q") == "v" and item.get("f") == "0,0,0,0"
        )
        samples[time].append(Sample(value if isfinite(value) else None, pass_flags))
    return Product(
        dict(samples),
        invalid,
        "returned" if samples else "no_timestamp_rows",
        "",
        "receipt_and_payload_id" if metadata is not None else "receipt_only",
    )


def block_samples(
    product: Product,
    expected: list[datetime],
    start: datetime,
    stop: datetime,
) -> tuple[dict[datetime, float], Row]:
    """Account for missing, duplicate, flagged, nonnumeric, and off-grid rows."""
    valid: dict[datetime, float] = {}
    missing = duplicate = flagged = nonnumeric = 0
    for time in expected:
        rows = product.samples.get(time, [])
        missing += int(not rows)
        duplicate += max(0, len(rows) - 1)
        flagged += sum(not row.pass_flags for row in rows)
        nonnumeric += sum(row.value_m is None for row in rows)
        if len(rows) == 1 and rows[0].pass_flags and rows[0].value_m is not None:
            valid[time] = rows[0].value_m
    on_grid = set(expected)
    off_grid = sum(
        len(rows)
        for time, rows in product.samples.items()
        if start <= time < stop and time not in on_grid
    )
    return valid, dict(
        missing_slots=missing,
        duplicate_excess=duplicate,
        flagged_rows=flagged,
        nonnumeric_rows=nonnumeric,
        off_grid_rows=off_grid,
        usable_slots=len(valid),
    )


def residual_window(observed: Product, predicted: Product, start: datetime, stop: datetime) -> Row:
    """Return exact paired support and gated unscaled median absolute deviation."""
    if start.utcoffset() != timedelta(0) or stop - start != BLOCK:
        raise ValueError("Expected one six-hour UTC block")
    first = start.replace(minute=start.minute // 6 * 6, second=0, microsecond=0)
    if first < start:
        first += STEP
    expected = [first + i * STEP for i in range(60)]
    obs, obs_qc = block_samples(observed, expected, start, stop)
    pred, pred_qc = block_samples(predicted, expected, start, stop)
    longest = streak = 0
    residuals: list[float] = []
    for time in expected:
        if time in obs and time in pred:
            residuals.append(obs[time] - pred[time])
            streak = 0
        else:
            streak += 1
            longest = max(longest, streak)
    paired = len(residuals)
    enough = paired >= MIN_PAIRED
    median = mad = None
    if enough:
        values = np.asarray(residuals)
        median = float(np.median(values))
        mad = float(np.median(abs(values - median)))
    row: Row = dict(
        expected_slots=60,
        minimum_paired_slots=MIN_PAIRED,
        matched_slots=paired,
        matched_fraction=paired / 60,
        longest_unmatched_slots=longest,
        support_pass=enough,
        residual_median_m=median,
        residual_mad_m=mad,
        status="supported"
        if enough
        else (
            "product_unavailable"
            if observed.state != "returned" or predicted.state != "returned"
            else "below_support_gate"
        ),
    )
    for label, qc in (("observation", obs_qc), ("prediction", pred_qc)):
        row.update({f"{label}_{key}": value for key, value in qc.items()})
    return row


def read_receipt(root: Path, receipt: dict[str, str], start: datetime, stop: datetime) -> Product:
    """Verify the declared six-minute request scope and hash before parsing."""
    product = receipt["product"]
    relative = RAW / receipt["event_id"] / receipt["station_id"] / f"{product}.json"
    status = verify_receipt(receipt, relative, start, stop)
    if product == "predictions" and parse_qs(urlsplit(receipt["url"]).query).get("interval") != [
        "6"
    ]:
        raise ValueError(f"Prediction interval is not six minutes: {relative}")
    if status != 200:
        if receipt["path"] or receipt["sha256"]:
            checked_bytes(root, str(relative), receipt["sha256"])
        return Product({}, 0, "http_unavailable", f"HTTP {status}", "receipt_only")
    if receipt["path"] != str(relative) or not receipt["sha256"]:
        raise ValueError(f"No saved HTTP 200 response: {relative}")
    payload = checked_bytes(root, str(relative), receipt["sha256"])
    return parse_product(payload, receipt["station_id"], product)


def write_table(path: Path, rows: list[Row]) -> None:
    """Write summaries only, preserving blank undefined statistics."""
    with path.open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run(root: Path, output: Path) -> None:
    """Audit the fixed seven station-event pairs and their six equal blocks."""
    if any((output / name).exists() for name in ("residuals.csv", "residual-windows.csv")):
        raise ValueError("Residual output files must be new")
    targets = [
        row
        for row in csv_rows(checked_bytes(root, str(RECORD_QC), QC_SHA256))
        if row["app_metrics_match"] == "False"
    ]
    exact = {(row["event_id"], row["station_id"]) for row in targets}
    indexed: dict[str, dict[tuple[str, str], dict[str, str]]] = {}
    for product, path in (("water_level", RECEIPTS), ("predictions", PREDICTION_RECEIPTS)):
        rows = [r for r in csv_rows((root / path).read_bytes()) if r["product"] == product]
        receipts = {(r["event_id"], r["station_id"]): r for r in rows}
        if len(targets) != 7 or len(rows) != 7 or receipts.keys() != exact:
            raise ValueError(f"Unexpected seven-pair receipt inventory: {product}")
        indexed[product] = receipts
    stations: list[Row] = []
    all_windows: list[Row] = []
    for target in targets:
        event, station = target["event_id"], target["station_id"]
        start = utc(target["window_start_utc"])
        stop = utc(target["window_end_utc_exclusive"])
        if stop - start != 6 * BLOCK:
            raise ValueError("Expected the frozen [-6h,+30h) station window")
        observed_receipt = indexed["water_level"][event, station]
        predicted_receipt = indexed["predictions"][event, station]
        observed = read_receipt(root, observed_receipt, start, stop)
        predicted = read_receipt(root, predicted_receipt, start, stop)
        windows: list[Row] = []
        for i in range(6):
            begin = start + i * BLOCK
            end = begin + BLOCK
            metrics = residual_window(observed, predicted, begin, end)
            base = windows[0] if windows else None
            linked = bool(base and base["support_pass"] and metrics["support_pass"])
            windows.append(
                dict(
                    event_id=event,
                    station_id=station,
                    block_start_hour=-6 + 6 * i,
                    block_stop_hour=6 * i,
                    window_start_utc=begin.isoformat(),
                    window_stop_utc_exclusive=end.isoformat(),
                    **metrics,
                    linked_to_pre_block=linked,
                    median_change_from_pre_m=(
                        float(str(metrics["residual_median_m"]))
                        - float(str(base["residual_median_m"]))
                        if linked and base
                        else None
                    ),
                    mad_change_from_pre_m=(
                        float(str(metrics["residual_mad_m"])) - float(str(base["residual_mad_m"]))
                        if linked and base
                        else None
                    ),
                )
            )
        all_windows.extend(windows)
        stations.append(
            dict(
                event_id=event,
                station_id=station,
                observation_state=observed.state,
                prediction_state=predicted.state,
                observation_message=observed.message,
                prediction_message=predicted.message,
                observation_station_identity=observed.identity,
                prediction_station_identity=predicted.identity,
                observation_http_status=observed_receipt["http_status"],
                prediction_http_status=predicted_receipt["http_status"],
                observation_sha256=observed_receipt["sha256"],
                prediction_sha256=predicted_receipt["sha256"],
                observation_invalid_timestamp_rows=observed.invalid_timestamps,
                prediction_invalid_timestamp_rows=predicted.invalid_timestamps,
                observation_outside_window_rows=sum(
                    len(v) for t, v in observed.samples.items() if not start <= t < stop
                ),
                prediction_outside_window_rows=sum(
                    len(v) for t, v in predicted.samples.items() if not start <= t < stop
                ),
                expected_slots=360,
                matched_slots=sum(int(str(row["matched_slots"])) for row in windows),
                pre_block_support_pass=windows[0]["support_pass"],
                supported_post_blocks=sum(row["support_pass"] is True for row in windows[1:]),
                linked_post_blocks=sum(row["linked_to_pre_block"] is True for row in windows[1:]),
                limitation=LIMITATION,
            )
        )
    output.mkdir(parents=True, exist_ok=True)
    write_table(output / "residuals.csv", stations)
    write_table(output / "residual-windows.csv", all_windows)


def main() -> None:
    """Run on selected archived receipts, with no provider requests."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=ROOT)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    run(args.source_root, args.output_dir)


if __name__ == "__main__":
    main()
