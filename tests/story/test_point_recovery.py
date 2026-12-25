"""Retain the separate masks, clocks and source limits in the earthquake experiments."""

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from scripts.story import point_review as points
from scripts.story import tocopilla_long as long
from scripts.story.retain_travel import ROOT, STORY


def test_separate_point_coverage(tmp_path: Path) -> None:
    points.check_pin(points.OUT / "index.json", points.INDEX)
    records = json.loads((points.OUT / "index.json").read_bytes())
    assert [v["counts"]["valid"] for v in records.values()] == [848170, 761505, 777289, 796003]
    rows = list(csv.DictReader((points.OUT / "events.csv").read_text().splitlines()))
    assert len(rows) == 49 and sum(int(r["standard_count"]) for r in rows) == 154
    assert {r["event_id"] for r in rows if r["interactive"] == "false"} == {
        "usp000fshy",
        "usp000jrsw",
        "usp000juhz",
    }
    for row in rows:
        if row["event_id"] in records:
            assert row["point_only"] == row["event_id"] + "/gebco2_minus_etopo2"
            assert row["standard_count"] == "0" and row["release"] == "withheld"
            m = records[row["event_id"]]
            assert m["seeds"]["etopo2"] == m["seeds"]["gebco2"]
            assert ("gebco6" in m["seeds"]) == (m["native_check"] == "required")
    if (points.LOCAL / "first/index.json").exists():
        points.review(points.LOCAL / "first", tmp_path)
        assert (tmp_path / "events.csv").read_bytes() == (points.OUT / "events.csv").read_bytes()


def samples(path: Path) -> dict[tuple[str, str, int], float]:
    with path.open() as stream:
        return {
            (r["probe"], r["arcmin"], int(r["elapsed_s"])): float(r["eta_m"])
            for r in csv.DictReader(stream)
        }


@pytest.mark.parametrize("suffix", ["", "-product", "-time"])
def test_long_against_original_and_thresholds(suffix: str) -> None:
    stem = long.CASE + suffix
    meta = json.loads((long.OUT / (stem + ".json")).read_bytes())
    assert meta["horizon_s"] == 3660 and meta["bounds_deg_e_n"] == list(long.BOUNDS)
    assert (
        meta["nearest_probe_to_boundary_lower_km"]
        > meta["max_initial_depth_linear_wave_distance_km"]
    )
    traces = samples(long.OUT / (stem + ".csv"))
    old = samples(STORY / f"sift-wave-v1/tocopilla{suffix}.csv")
    assert all(traces[key] == v for key, v in old.items())
    baseline = samples(long.OUT / "tocopilla-long.csv")
    assert len(traces) == 61 * 6 * (1 if suffix else 2)
    for i in range(1, 7):
        probe = f"p{i}"
        a = np.array([traces[probe, "2" if suffix else "4", s] for s in range(0, 3601, 60)])
        b = np.array([baseline[probe, "2", s] for s in range(0, 3601, 60)])
        check = long.pilot.compare(a, b)
        saved = meta["comparisons"][probe]
        assert check["status"] == saved["status"]
        assert check["first_crossings_s"] == saved["first_crossings_s"]
        assert check["normalized_linf"] == pytest.approx(saved["normalized_linf"], abs=2e-6)
        if i >= 4:
            assert saved["status"] == "caution"
            assert saved["first_crossings_s"][1] == [None, None]
            assert set(saved["first_crossings_s"][0]) <= {2400, 2460}
    with (long.OUT / (stem + ".csv")).open() as stream:
        for row in csv.DictReader(stream):
            if row["probe"] in {"p4", "p5", "p6"}:
                assert (float(row["lon_e"]), float(row["lat_n"])) == long.CANDIDATES[
                    int(row["probe"][1]) - 4
                ]


def test_deployment_evidence() -> None:
    from scripts.story.screen_pacific_deployments import INVENTORY_SHA256

    folder = ROOT / "data/raw/tocopilla-long-v1"
    if not (folder / "dart_inventory.json").exists():
        pytest.skip("Local NOAA inventory absent")
    points.check_pin(folder / "dart_inventory.json", INVENTORY_SHA256)
    points.check_pin(
        folder / "network.pdf", "266c945677316e77d3e95ace9880d09757c682c2570f13a5d1b8ba13198672b2"
    )
    data = json.loads((folder / "dart_inventory.json").read_bytes())["regions"]["Pacific"][
        "deployments"
    ]
    assert not any(r["group"] == "32401" for r in data)
    inside = {
        r["group"]
        for r in data
        if r["start"] < "2012-10-28" < r["end"]
        and r["group"].startswith("464")
        and 217 < r["longitude"] % 360 < 237
        and 45 < r["latitude"] < 61
    }
    assert inside == {"46404", "46419"}
