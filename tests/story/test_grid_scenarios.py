"""D-037 event identity and source-setting regressions."""

from pathlib import Path

import numpy as np
import pytest

from analysis.story.bathymetry import BathymetryGrid
from scripts.story import grid_scenarios


def test_reviewed_cohort_is_exact_and_distinguishes_aitape_events() -> None:
    try:
        cases = grid_scenarios.candidates()
    except FileNotFoundError as exc:
        if exc.filename != str(grid_scenarios.CATALOG) or grid_scenarios.CATALOG.is_symlink():
            raise
        # The generated event index is optional; the tracked receipts are not.
        for path, pin in grid_scenarios.INPUTS.items():
            if path != grid_scenarios.CATALOG:
                grid_scenarios.verified(path, pin)
        pytest.skip("Generated app/demo-public/data/events.json is not available")
    assert len(cases) == 32
    assert sum(case.cohort == "noaa" for case in cases.values()) == 8
    assert sum(case.cohort == "ih" for case in cases.values()) == 24
    assert "usp0008rpa" not in cases  # 1998 slump hold, not the 2002 catalog event
    assert "usp0007jcu" not in cases  # compound hold
    assert cases["us20003k7a"].cohort == "noaa"
    assert cases["usp000bbpf"].cohort == "ih"
    assert "usp0008mdk" not in cases  # a retained case, but not in this experiment


@pytest.mark.parametrize(
    ("elevation", "state"), [(-25.0, "wet"), (0.0, "dry"), (np.nan, "missing")]
)
def test_north_seed_uses_only_the_immediate_cell(elevation: float, state: str) -> None:
    grid = BathymetryGrid(
        np.array([151.0, 151.0333333, 151.0666667]),
        np.array([-2.0333333, -2.0, -1.9666667, -1.9333333]),
        np.array(
            [
                [-10.0, -10.0, -10.0],
                [-10.0, -10.0, -10.0],
                [-10.0, elevation, -10.0],
                [-10.0, -10.0, -10.0],
            ]
        ),
    )
    expected = (2, 1) if state == "wet" else None
    assert grid_scenarios.north_seed(grid, (1, 1)) == (expected, state)
    assert grid_scenarios.north_seed(grid, (3, 1)) == (None, "outside")
    with pytest.raises(ValueError, match="ascending latitude"):
        grid_scenarios.north_seed(
            BathymetryGrid(grid.lon, grid.lat[::-1], grid.elevation_m), (1, 1)
        )


def test_routing_refuses_existing_output_or_an_event_on_hold(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(grid_scenarios, "LOCAL_ROOT", tmp_path)
    event: grid_scenarios.CatalogEvent = {
        "event_id": "us20003k7a",
        "origin_time_utc": "2000-01-01T12:00:00Z",
        "latitude": 0.0,
        "longitude": 0.0,
        "layers": None,
    }
    cohort = {event["event_id"]: grid_scenarios.Case(event, "noaa", {})}
    monkeypatch.setattr(grid_scenarios, "candidates", lambda: cohort)
    fresh = tmp_path / "new"
    with pytest.raises(ValueError, match="not in the D-037 scenario cohort"):
        grid_scenarios.build(tmp_path, fresh, "usp0008rpa")
    assert not fresh.exists()
    existing = tmp_path / "existing"
    existing.mkdir()
    with pytest.raises(ValueError, match="new directory"):
        grid_scenarios.build(tmp_path, existing, event["event_id"])
