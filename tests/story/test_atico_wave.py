"""Offline checks for the conditional Atico experiment."""

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from scripts.story import atico_wave as wave


def test_source_fails_closed_on_unverified_bytes(tmp_path: Path) -> None:
    path = tmp_path / "unknown.fsp"
    path.write_bytes(b"% altered\n")
    with pytest.raises(ValueError):
        wave.read_source(path)


@pytest.mark.skipif(not wave.FSP.exists(), reason="Pinned USGS data unavailable")
def test_geometry_clock_and_rounded_patch_moment() -> None:
    rows = wave.read_source(wave.FSP)
    assert rows.shape == (330, 10)
    assert rows[149, [0, 1, 4, 7]].tolist() == pytest.approx([-16.26, -73.64, 33.0, 3.4])
    assert np.flatnonzero(rows[:, 7] == 0).tolist() == [0]
    assert rows[0, :2].tolist() == pytest.approx([-18.6609, -71.9938])
    assert rows[:, 9].sum() == pytest.approx(4.8930718e21)
    assert float((rows[:, 7] + rows[:, 8]).max()) == pytest.approx(207.6)
    for column, value in ((1, -72.7), (4, 0.0), (7, -0.1), (8, 0.0), (9, float("nan"))):
        changed = rows.copy()
        changed[1, column] = value
        with pytest.raises(ValueError):
            wave.validate(changed)
    with pytest.raises(ValueError):
        wave.validate(rows[1:])


def test_probe_alignment_fails_closed(tmp_path: Path) -> None:
    path = tmp_path / "traces.csv"
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["probe", "lon_e", "lat_n", "elapsed_s", "eta_m"])
        for probe, point in wave.SITES.items():
            for t in range(0, wave.HORIZON_SECONDS, wave.REPORT_SAMPLE_SECONDS):
                writer.writerow([probe, *point, t, t / 60000])
    assert wave.traces(path)["p1"][-1] == pytest.approx(0.024)
    payload = path.read_text()
    for mismatch in (
        payload.replace("p2", "p3", 1),
        payload.replace(",60,", ",61,", 1),
        payload.splitlines(keepends=True)[:-1],
    ):
        path.write_text("".join(mismatch), encoding="utf-8")
        with pytest.raises(ValueError):
            wave.traces(path)


@pytest.mark.skipif(not (wave.OUT / "comparisons.json").exists(), reason="Requires all local runs")
def test_matched_trials_share_motion_and_preserve_threshold_sensitivity() -> None:
    summary = json.loads((wave.OUT / "comparisons.json").read_bytes())
    reference = wave.traces(wave.OUT / "etopo2.csv")
    source = json.loads((wave.OUT / "source.json").read_bytes())
    for mode in wave.MODES:
        metadata = json.loads((wave.OUT / f"{mode}.json").read_bytes())
        assert metadata["dtopo_sha256"] == source["dtopo_sha256"]
        assert min(metadata["depth_min_m"]) > 100.0
        trial = wave.traces(wave.OUT / f"{mode}.csv")
        if mode != "etopo2":
            for probe in wave.SITES:
                assert (
                    wave.compare(trial[probe], reference[probe])
                    == summary["runs"][mode]["comparison"][probe]
                )
    assert np.abs(reference["p3"]).max() < 0.05
    assert np.abs(wave.traces(wave.OUT / "etopo4.csv")["p3"]).max() > 0.05


def test_prevent_unmatched_refinement_and_nonfinite_windows() -> None:
    from scripts.story import atico_refined as finer

    with pytest.raises(ValueError, match="half-CFL"):
        wave.diagnostic("etopo2", Path("unused"), refined=True)
    with pytest.raises(ValueError):
        finer.sampled_duration(np.array([0.0, np.nan]), 0.01)


def test_sampled_duration_distinguishes_gaps_and_end_censoring() -> None:
    from scripts.story import atico_refined as finer

    trace = np.array([0.0, 0.01, -0.05, 0.0, 0.01])
    assert finer.sampled_duration(trace, 0.01) == {
        "count": 3,
        "first_s": 60,
        "last_s": 240,
        "exceeds_at_last_sample": True,
        "left_sampled_support_s": 120,
    }
    last = finer.sampled_duration(np.array([0.0, 0.0, -0.05]), 0.05)
    assert last["exceeds_at_last_sample"]
    assert last["first_s"] == 120
    assert last["left_sampled_support_s"] == 0
    empty = finer.sampled_duration(np.zeros(4), 0.01)
    assert empty["count"] == 0
    assert empty["first_s"] is None


@pytest.mark.skipif(
    not (wave.OUT / "refined/comparisons.json").exists(), reason="Local refinement needed"
)
def test_refined_controls_and_stored_pairs() -> None:
    from scripts.story import atico_refined as finer

    for name, value in finer.PINS.items():
        wave.check_pin(wave.OUT / name, value)
    comparison = json.loads((finer.OUT / "comparisons.json").read_bytes())
    source = json.loads((finer.OUT / "source.json").read_bytes())
    old = json.loads((wave.OUT / "half.json").read_bytes())
    trial = json.loads((finer.OUT / "half.json").read_bytes())
    assert source["knots"] == 417
    assert source["shared_frames_byte_identical"] == 105
    assert (source["knots"] - 1) * source["dtopo_dt_s"] == 208
    assert old["dtopo_sha256"] != trial["dtopo_sha256"] == source["dtopo_sha256"]
    for key in (
        "arcmin",
        "target_cfl",
        "ramp_max_step_s",
        "solver_sha256",
        "topo_sha256",
        "input_sha256",
        "bounds_deg_e_n",
        "horizon_s",
    ):
        assert trial[key] == old[key]
    a = wave.traces(finer.OUT / "half.csv")
    b = wave.traces(wave.OUT / "half.csv")
    for name in wave.SITES:
        assert comparison["reports"][name] == finer.pair_report(a[name], b[name])
    assert comparison["reports"]["p3"]["duration"][1]["refined"]["exceeds_at_last_sample"]
