"""Regression checks for the Aitape clock and spatial feasibility audit."""

import csv
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from scripts.story.aitape_source import (
    EARTHQUAKE_LON_LAT,
    MAINSHOCK,
    audit,
    clock_record,
    frame_bracket,
    span_at_grid,
)

ROOT = Path(__file__).resolve().parents[2]


def test_1998_and_2002_catalog_ids_are_not_interchanged() -> None:
    """Match the tracked model inventory and cross-check local inputs when available."""
    models = ROOT / "artifacts/eda/story/pacific-coverage-v1/models.csv"
    with models.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    catalog_path = ROOT / "app/demo-public/data/events.json"
    catalog = (
        json.loads(catalog_path.read_text(encoding="utf-8")) if catalog_path.is_file() else None
    )
    for eid, epoch, coords in (
        ("usp0008rpa", MAINSHOCK, EARTHQUAKE_LON_LAT),
        ("usp000bbpf", datetime.fromisoformat("2002-09-08T18:44:23.710+00:00"), (142.945, -3.302)),
    ):
        (model,) = (row for row in rows if row["event_id"] == eid)
        assert datetime.fromisoformat(model["origin_utc"]) == epoch
        assert (float(model["longitude"]), float(model["latitude"])) == coords
        if catalog is not None:
            (event,) = (row for row in catalog["events"] if row["event_id"] == eid)
            assert datetime.fromisoformat(event["origin_time_utc"]) == epoch
            assert (event["longitude"], event["latitude"]) == coords
        raw = ROOT / f"data/raw/usgs/screen-v1/{eid}.geojson"
        if raw.is_file():
            feature = json.loads(raw.read_text(encoding="utf-8"))
            assert feature["id"] == eid
            assert datetime.fromtimestamp(feature["properties"]["time"] / 1000, UTC) == epoch
            assert tuple(feature["geometry"]["coordinates"][:2]) == coords


def test_delayed_phase_is_not_an_observation_or_wave() -> None:
    """The assumed midpoint implies a distinct onset wholly between two frames."""
    record = audit()
    assert record["event_id"] == "usp0008rpa"
    assert record["separate_event_id_not_used"] == "usp000bbpf"
    assert record["status"] == "hold_physical_wave"
    assert clock_record(datetime.fromisoformat("1998-07-17T09:01:10+00:00")) == {
        "utc": "1998-07-17T09:01:10.000+00:00",
        "mainshock_elapsed_s": pytest.approx(716.72),
        "frame_bracket_elapsed_s": (600, 1200),
    }


def test_frame_edges_and_invalid_input() -> None:
    """Exact samples are not bracketed by a spurious later frame."""
    assert frame_bracket(0) == (0, 0)
    assert frame_bracket(600) == (600, 600)
    assert frame_bracket(600.1) == (600, 1200)
    with pytest.raises(ValueError):
        frame_bracket(-1)
    with pytest.raises(ValueError):
        frame_bracket(5, 0)
    with pytest.raises(ValueError, match="UTC"):
        clock_record(datetime.fromisoformat("1998-07-17T09:02:00"))


def test_physical_width_about_one_native_spacing_and_subcell_at_6min() -> None:
    """Geographic cell spacing changes with latitude and scales with arcminutes."""
    fine, coarse = span_at_grid(2), span_at_grid(6)
    assert fine["cell_ns_km"] == pytest.approx(3.7064975548)
    assert fine["cell_ew_km"] == pytest.approx(3.7018191551, rel=1e-6)
    assert coarse["width_in_local_cell_spacings"] == pytest.approx((0.377715, 0.378192), rel=1e-5)
    assert coarse["travel_in_local_cell_spacings"] == pytest.approx((0.0881, 0.0882), rel=0.002)
    with pytest.raises(ValueError):
        span_at_grid(0)
