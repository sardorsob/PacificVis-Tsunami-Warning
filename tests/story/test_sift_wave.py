"""Offline regression checks for the bounded SIFT sensitivity experiment."""

import hashlib
from pathlib import Path

import numpy as np
import pytest

from scripts.story import sift_wave as wave


def test_local_geometry_and_hypothetical_slip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    catalog = tmp_path / "unit.dat"
    line = "a, unused, 290, -21.3, 1, 359, 33, 24.34, 100, 50, 90\n"
    catalog.write_text(line, encoding="ascii")
    monkeypatch.setattr(wave, "CATALOG_SHA256", hashlib.sha256(catalog.read_bytes()).hexdigest())
    (rectangle,) = wave.rectangles(catalog, {"a": 1.65})
    assert rectangle == dict(
        longitude=290,
        latitude=-21.3,
        slip=1.65,
        strike=359,
        dip=33,
        depth=24340,
        length=100000,
        width=50000,
        rake=90,
        mu=4e10,
    )
    with pytest.raises(ValueError, match="Missing"):
        wave.rectangles(catalog, {"b": 1})
    with pytest.raises(ValueError, match="slip"):
        wave.rectangles(catalog, {"a": float("nan")})
    catalog.write_text(line + line, encoding="ascii")
    with pytest.raises(ValueError, match="Unverified"):
        wave.rectangles(catalog, {"a": 1})


def test_refuse_unpinned_solver_and_previous_output(tmp_path: Path) -> None:
    solver = tmp_path / "solver"
    solver.write_text("ignored", encoding="ascii")
    with pytest.raises(ValueError, match="Unverified"):
        wave.run_case("tocopilla", solver, tmp_path, tmp_path)
    (tmp_path / "tocopilla.csv").touch()
    with pytest.raises(FileExistsError):
        wave.run_case("tocopilla", solver, tmp_path, tmp_path)


def test_thresholds_are_absolute_and_elapsed_from_the_first_sample() -> None:
    reference = np.array([0.0, -0.01, -0.05, -0.08])
    test = np.array([0.0, 0.0, -0.049, -0.08])
    result = wave.compare(test, reference)
    assert result["first_crossings_s"] == [[120, 60], [180, 120]]
    assert result["normalized_linf"] == pytest.approx(0.125)
    assert result["status"] == "within pilot tolerances"
    assert wave.compare(reference, -reference)["status"] == "caution"


def test_absent_crossing_is_not_a_match_and_nonfinite_values_fail() -> None:
    below = np.array([0.0, 0.04])
    result = wave.compare(below, below)
    assert result["first_crossings_s"] == [[60, 60], [None, None]]
    assert result["status"] == "caution"
    for trial in [np.array([0.0, np.nan]), np.zeros(1), np.zeros((2, 1))]:
        with pytest.raises(ValueError):
            wave.compare(below, trial)
