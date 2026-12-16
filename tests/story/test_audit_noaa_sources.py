import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import numpy as np
import pytest

from analysis.story.bathymetry import BathymetryGrid
from scripts.story.audit_noaa_sources import SOURCES, cell_metadata, ncei_coordinates


def test_origin_coordinates_preserve_lon_lat_order_and_reject_changed_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    event_id = "usp000h1ys"
    spec = SOURCES[event_id]
    raw = json.dumps(
        {
            "items": [
                {
                    "id": 4440,
                    "year": 2009,
                    "month": 9,
                    "day": 29,
                    "hour": 17,
                    "minute": 48,
                    "second": 10.9,
                    "latitude": -15.489,
                    "longitude": -172.095,
                    "locationName": "SAMOA ISLANDS",
                    "country": "SAMOA",
                }
            ],
            "totalItems": 1,
        }
    ).encode()
    path = tmp_path / spec.event_path
    path.parent.mkdir(parents=True)
    path.write_bytes(raw)
    monkeypatch.setitem(SOURCES, event_id, replace(spec, event_sha256=sha256(raw).hexdigest()))
    assert ncei_coordinates(tmp_path, event_id) == (-172.095, -15.489)
    path.write_bytes(raw + b" ")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        ncei_coordinates(tmp_path, event_id)


def test_source_cells_record_land_and_missing_values_without_relocation() -> None:
    grid = BathymetryGrid(
        lon=np.array([-135.0, -45.0, 45.0, 135.0]),
        lat=np.array([-45.0, 45.0]),
        elevation_m=np.array([[-250.0, 10.0, -30.0, np.nan], [-4.0, -5.0, -6.0, -7.0]]),
    )
    dry = cell_metadata(grid, -45.0, -45.0, "usgs")
    assert (dry["usgs_col"], dry["usgs_cell_state"], dry["usgs_cell_elevation_m"]) == (1, "dry", 10)
    assert dry["usgs_cell_depth_m"] is None
    assert dry["usgs_cell_offset_km"] == 0
    missing = cell_metadata(grid, 135.0, -45.0, "ncei")
    assert (missing["ncei_col"], missing["ncei_cell_state"], missing["ncei_cell_depth_m"]) == (
        3,
        "nodata",
        None,
    )
