"""Checks for the numerical pilot's bathymetry and solver output interfaces."""

from pathlib import Path

import numpy as np
import pytest

from analysis.story.bathymetry import BathymetryGrid
from scripts.story.gisborne_pilot import crop_across_dateline, probe_series


def test_etopo_registration_preserved_across_dateline() -> None:
    lon = -180.0 + (np.arange(10800) + 0.5) / 30
    lat = -43.5 + (np.arange(390) + 0.5) / 30
    grid = BathymetryGrid(
        lon, lat, np.broadcast_to(np.arange(10800, dtype=float), (len(lat), len(lon)))
    )
    cropped = crop_across_dateline(grid)
    seam = int(np.searchsorted(cropped.lon, 180))
    assert cropped.lon[seam - 1 : seam + 1] == pytest.approx([179.9833333333, 180.0166666667])
    assert cropped.elevation_m[0, seam - 1 : seam + 1].tolist() == [10799, 0]


def test_probe_requires_wet_samples_and_refuses_extrapolation(tmp_path: Path) -> None:
    path = tmp_path / "gauge00001.txt"
    content = "# level, time, q[1], eta, aux[]\n1 0.0 2000.00 0.00\n1 10.0 2000.02 0.02\n"
    path.write_text(content, encoding="utf-8")
    assert probe_series(path, np.array([5.0])).tolist() == pytest.approx([0.01])
    with pytest.raises(ValueError, match="support"):
        probe_series(path, np.array([11.0]))
    path.write_text(content.replace("2000.02", "0.0"), encoding="utf-8")
    with pytest.raises(ValueError, match="dry"):
        probe_series(path, np.array([5.0]))
