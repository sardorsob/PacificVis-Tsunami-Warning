import hashlib
import io
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import h5py  # pyright: ignore[reportMissingTypeStubs]
import numpy as np
import pytest

from scripts.story import screen_tsusy
from scripts.story.screen_tsusy import catalog_row, inspect_grid, screen, support


def test_exact_event_and_local_time_never_accept_nearby_shock() -> None:
    event = {"event_id": "us2000cmy3", "origin_utc": "2018-01-23T09:31:40.890Z"}
    row = {
        "usgsId": "us2000cmy3",
        "usgsDateTime": "2018-01-23T10:31:40.89",
        "tsusyExecuted": True,
        "tsusyStepsPath": "261_km_SE_of_Chiniak,_Alaska_us2000cmy3/output/IHTsusyTTT_us2000cmy3.nc",
    }
    assert catalog_row(event, [row])[0] == "candidate"
    assert catalog_row(event, [dict(row, usgsId="other")])[0] == "no_exact_id"
    assert catalog_row(event, [row, row])[0] == "ambiguous"
    assert catalog_row(event, [dict(row, tsusyStepsPath="../file.nc")])[0] == "path_hold"
    assert catalog_row(event, [dict(row, usgsDateTime="2018-01-23T09:31:40.89")])[0] == "clock_hold"


def test_support_keeps_zero_and_rejects_infinities_and_missing_or_negative_cells() -> None:
    a = np.array([[0, 1.1, 1.2], [np.nan, -np.inf, 2.5], [-1, np.inf, 2.9]])
    assert support(a) == (5, 2.9, [1, 2])
    with pytest.raises(ValueError):
        support(np.full((3, 3), np.nan))


def test_support_neither_bridges_missing_cells_nor_wraps_the_longitude_seam() -> None:
    assert support(np.array([[0.0, np.nan, 4.0], [np.nan, np.nan, 4.2]])) == (3, 4.2, [])


def _grid(west: float) -> bytes:
    raw = io.BytesIO()
    with h5py.File(raw, "w") as dataset:
        create = cast(
            Callable[..., Any],
            dataset.create_dataset,  # pyright: ignore[reportUnknownMemberType]
        )
        lon: Any = create("longitude", data=west + np.arange(2700) * (8 / 60))
        lat: Any = create("latitude", data=-77.6 + np.arange(1165) * (8 / 60))
        grid: Any = create(
            "TTT", shape=(2700, 1165), dtype="f8", fillvalue=np.nan, chunks=(16, 128)
        )
        for axis, coord, units in [(0, lon, b"degrees_east"), (1, lat, b"degrees_north")]:
            coord.attrs["units"] = units
            coord.make_scale()
            grid.dims[axis].attach_scale(coord)
        grid.attrs["_FillValue"] = [np.nan]
        grid[:2, 0] = [0, 3.2]
    return raw.getvalue()


@pytest.mark.parametrize("west", [-36.0, 106.4])
def test_native_shifted_longitude_preserves_registration_and_support(west: float) -> None:
    row = inspect_grid(_grid(west))
    assert row["west"] == west
    assert row["units"] == "absent"
    assert row["bracketed_levels"] == "1 2 3"
    assert row["finite_nonnegative"] == 2
    assert row["max_value"] == 3.2
    with pytest.raises(ValueError, match="off-register longitude"):
        inspect_grid(_grid(west + 0.01))


def test_offline_screen_records_each_input_and_the_exact_unavailable_shing_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(screen_tsusy, "RAW", tmp_path)
    eid = "usp000d3ka"
    event = {"event_id": eid, "origin_utc": "2004-09-05T10:07:07.820Z"}
    shing = {
        "usgsId": eid,
        "usgsDateTime": "2004-09-05T12:07:07.82",
        "tsusyExecuted": True,
        "tsusyStepsPath": f"94_km_SE_of_Shing?,_Japan_{eid}/output/IHTsusyTTT_{eid}.nc",
    }
    catalog = tmp_path / "2004-09-05.json"
    raw = json.dumps([shing]).encode()
    catalog.write_bytes(raw)
    row = screen(event, fetch=False)
    assert row["status"] == "unavailable"
    assert "%EF%80%BF" in str(row["grid_url"])
    assert "%3F" in str(row["api_grid_url"])
    assert row["catalog_sha256"] == hashlib.sha256(raw).hexdigest()
    assert "grid_sha256" not in row
    assert "404" in str(row["error"]) and "400" in str(row["error"])

    eid = "us2000cmy3"
    event = {"event_id": eid, "origin_utc": "2018-01-23T09:31:40.890Z"}
    catalog = tmp_path / "2018-01-23.json"
    catalog.write_text(
        json.dumps(
            [
                {
                    "usgsId": eid,
                    "usgsDateTime": "2018-01-23T10:31:40.89",
                    "tsusyExecuted": True,
                    "tsusyStepsPath": f"Chiniak,_Alaska_{eid}/output/IHTsusyTTT_{eid}.nc",
                }
            ]
        ),
        encoding="utf-8",
    )
    data = _grid(106.4)
    (tmp_path / f"{eid}.nc").write_bytes(data)
    row = screen(event, fetch=False)
    assert row["status"] == "native_research_only"
    assert row["display_allowed"] == "false"
    assert row["catalog_file"] == catalog.name
    assert row["catalog_size"] == catalog.stat().st_size
    assert row["grid_file"] == f"{eid}.nc"
    assert row["grid_sha256"] == hashlib.sha256(data).hexdigest()
    assert row["size"] == len(data)
