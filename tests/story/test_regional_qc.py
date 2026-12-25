"""Recheck the frozen pressure comparison without redistributing measurements."""

import json
from datetime import timedelta

import pytest

from scripts.story.regional_qc import ORIGIN, TARGET, VARIANTS, compare, slots


def test_incomplete_pressure_is_never_filled() -> None:
    stamps = slots(ORIGIN - timedelta(hours=1), ORIGIN + timedelta(seconds=5340), 15)
    assert len(stamps) == 596
    values = dict.fromkeys(stamps, 0.0)
    del values[stamps[240]]
    with pytest.raises(ValueError, match="Incomplete"):
        compare(values, ORIGIN, 60, {}, 5340)


def test_recorded_comparison_limits() -> None:
    report = json.loads((TARGET / "audit.json").read_bytes())
    assert report["release"] == "withheld" and report["validated_arrivals"] == 0
    assert len(report["deployment_screen"]) == 10
    assert {r["deployment"] for r in report["deployment_screen"] if r["in_view"]} == {
        "46404_20121007to20150308",
        "46419_20120613to20150307",
    }
    assert set(report["comparisons"]) == {"32411", "32412", "46404", "46407"}
    for station, results in report["comparisons"].items():
        assert results["models"]["edge_km"] > results["models"]["screen_km"]
        assert (
            results["runs"][0]["n"]
            == {"46404": 356, "46407": 476, "32411": 396, "32412": 596}[station]
        )
        coverage = report["inputs"]["pressure"][station]
        assert (coverage["preceding_1h"], coverage["following_4h"]) == (240, 960)
    report = report["comparisons"]["46404"]
    main = report["runs"][0]
    assert main["n"] == 356 and main["offset_dbar"] == pytest.approx(0.0043)
    assert main["observed_signed_peak_dbar"] == pytest.approx(-0.1004)
    assert main["observed_abs_peak_s"] == pytest.approx(291.18)
    assert main["baseline"]["rmse_dbar"] == pytest.approx(0.015909, abs=1e-6)
    assert main["zero"]["rmse_dbar"] == pytest.approx(0.018571, abs=1e-6)
    assert len(report["prior_days"]) == 14
    for v in VARIANTS:
        assert all(r[v]["rmse_dbar"] < r["zero"]["rmse_dbar"] for r in report["runs"])
        assert sum(r[v]["rmse_dbar"] < r["zero"]["rmse_dbar"] for r in report["prior_days"]) == 1


def test_fitting_and_position_are_checked_before_scoring() -> None:
    from scripts.story.regional_qc import models

    row = dict(case="haida", station="46404", lon_e=231.22, lat_n=45.8525, fit_named=True)
    with pytest.raises(ValueError, match="fitted"):
        models(row)
    with pytest.raises(ValueError, match="Unmatched"):
        models({**row, "fit_named": False, "lat_n": 45.85})


def test_pressure_interpolation_preserves_utc_phase() -> None:
    import numpy as np

    samples = slots(ORIGIN - timedelta(minutes=60), ORIGIN + timedelta(minutes=1), 15)
    values = dict.fromkeys(samples, 2.0)
    for t in samples[-4:]:
        values[t] += (t - ORIGIN).total_seconds() / 60
    result = compare(values, ORIGIN, 60, {v: np.array([0.0, 1.0]) for v in VARIANTS}, 60)
    assert result["n"] == 4
    assert result["baseline"]["rmse_dbar"] < 1e-12
    assert result["observed_abs_peak_s"] == pytest.approx(51.18)
