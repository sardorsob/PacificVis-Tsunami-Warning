"""Check clock and native-grid exclusions without picking arrivals."""

import numpy as np
import pytest

from analysis.story.bathymetry import BathymetryGrid, FloatArray
from scripts.story import compare_pacific_reports as audit


def test_ntwc_uses_reported_clock_not_estimate_and_holds_preorigin() -> None:
    report = dict(
        reported_utc="2012-10-28T03:05:00Z",
        reported_minutes=0.853,
        reported_origin="usgs_reviewed",
        origin_offset_seconds=None,
        estimate_minutes=500.0,
        source_flags=[],
    )
    origin = "2012-10-28T03:04:08.820Z"
    minutes, status = audit.report_clock(report, origin)
    assert status == "ok"
    assert minutes == 0.853
    assert audit.report_clock(report | {"reported_minutes": 500.0}, origin)[1] == "clock_mismatch"
    assert (
        audit.report_clock(report | {"reported_utc": "2012-10-28T03:05:00"}, origin)[1]
        == "clock_invalid"
    )
    assert (
        audit.report_clock(report | {"source_flags": ["doubtful"]}, origin)[1]
        == "source_flags_hold"
    )
    assert (
        audit.report_clock(report | {"reported_utc": "2012-10-28T03:00:00Z"}, origin)[1]
        == "clock_nonpositive"
    )


def test_no_dry_or_unreachable_location_gains_a_discrepancy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lon, lat = np.array([-135.0, -45.0, 45.0, 135.0]), np.array([-45.0, 45.0])
    wet_z = np.full((2, 4), -4000.0)
    other_z = wet_z.copy()
    other_z[0, 2] = 10.0
    gebco, etopo = BathymetryGrid(lon, lat, wet_z), BathymetryGrid(lon, lat, other_z)

    def fake_solve(grid: BathymetryGrid, row: int, col: int, method: str) -> FloatArray:
        assert (row, col, method) == (0, 0, "fmm")
        return (
            np.array([[0.0, 120.0, 120.0, 200.0], [0.0, 0.0, 0.0, 0.0]])
            if grid is gebco
            else np.array([[0.0, 180.0, np.inf, np.inf], [0.0, 0.0, 0.0, 0.0]])
        )

    monkeypatch.setattr(audit, "solve", fake_solve)
    candidates: list[audit.Candidate] = [
        ({"reported_minutes": 10.0}, x, -45.0) for x in (-45.0, 45.0, 135.0)
    ]
    model = {"longitude": "-135", "latitude": "-45", "event_id": "synthetic"}
    for label in audit.GRIDS:
        model.update(
            {
                f"{label}_source_state": "wet_solved",
                f"{label}_source_row": "0",
                f"{label}_source_col": "0",
                f"{label}_source_elevation_m": "-4000",
            }
        )
    audit.compare_event({"gebco": gebco, "etopo": etopo}, candidates, model, float("inf"))
    paired, dry, disconnected = (row for row, _, _ in candidates)
    assert paired["status"] == "compared_descriptive"
    assert paired["gebco_modeled_minus_reported_min"] == -8.0
    assert paired["etopo_modeled_minus_reported_min"] == -7.0
    assert dry["status"] == "station_dry" and dry["etopo_cell_state"] == "dry"
    assert disconnected["status"] == "station_unreachable"
    assert disconnected["gebco_cell_state"] == "wet_reachable"
    assert all(row.get("gebco_modeled_minus_reported_min") is None for row in (dry, disconnected))
