"""Residual windows keep exact UTC, flags, and support boundaries explicit."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from scripts.story.audit_pacific_residuals import parse_product, residual_window

START = datetime(2012, 1, 1, 0, 0, 23, tzinfo=UTC)
STOP = START + timedelta(hours=6)
STATION = "1234567"


def observations(n: int) -> list[dict[str, str]]:
    return [
        {
            "t": (datetime(2012, 1, 1, tzinfo=UTC) + timedelta(minutes=6 * i)).strftime(
                "%Y-%m-%d %H:%M"
            ),
            "v": str(i),
            "f": "0,0,0,0",
            "q": "v",
        }
        for i in range(1, n + 1)
    ]


def test_support_gate_is_54_exact_pairs_and_mad_is_unscaled() -> None:
    data = observations(54)
    obs = parse_product(
        json.dumps({"metadata": {"id": STATION}, "data": data}).encode(), STATION, "water_level"
    )
    pred = parse_product(
        json.dumps({"predictions": [{"t": item["t"], "v": "0"} for item in data]}).encode(),
        STATION,
        "predictions",
    )
    row = residual_window(obs, pred, START, STOP)
    assert row["expected_slots"] == 60
    assert row["matched_slots"] == 54
    assert row["residual_median_m"] == 27.5
    assert row["residual_mad_m"] == 13.5
    data[1]["q"] = "p"
    obs = parse_product(
        json.dumps({"metadata": {"id": STATION}, "data": data}).encode(), STATION, "water_level"
    )
    row = residual_window(obs, pred, START, STOP)
    assert row["observation_flagged_rows"] == 1
    assert row["matched_slots"] == 53
    assert row["residual_median_m"] is None


def test_duplication_off_grid_and_wrong_station_fail_closed() -> None:
    data = observations(4)
    data.extend([data[0].copy(), {"t": "2012-01-01 00:12:01", "v": "2", "q": "v", "f": "0,0,0,0"}])
    data[2]["f"] = "0,1,0,0"
    obs = parse_product(
        json.dumps({"metadata": {"id": STATION}, "data": data}).encode(), STATION, "water_level"
    )
    pred = parse_product(
        json.dumps(
            {
                "predictions": [
                    {"t": "2012-01-01 00:12", "v": "1"},
                    {"t": "2012-01-01 00:24:01", "v": "1"},
                ]
            }
        ).encode(),
        STATION,
        "predictions",
    )
    row = residual_window(obs, pred, START, STOP)
    assert row["observation_duplicate_excess"] == 1
    assert row["observation_off_grid_rows"] == 1
    assert row["prediction_off_grid_rows"] == 1
    assert row["matched_slots"] == 1
    with pytest.raises(ValueError, match="station"):
        parse_product(b'{"metadata":{"id":"9000000"},"data":[]}', STATION, "water_level")
