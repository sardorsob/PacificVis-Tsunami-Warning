"""Keep source scenarios, standard eligibility and offline display coverage distinct."""

import csv
import json
from pathlib import Path

import pytest

from scripts.story.coverage_review import CASES, STORY, review
from scripts.story.fine_coverage import LOCAL, build

RESULT = STORY / "grid-review-v1"


def test_scenario_partition() -> None:
    rows = list(csv.DictReader((RESULT / "events.csv").read_text().splitlines()))
    assert len(rows) == len({r["event_id"] for r in rows}) == 49
    assert sum(int(r["standard_count"]) for r in rows) == 154
    assert sum(r["interactive"] == "true" for r in rows) == 42
    assert sum(r["fine_display"] == "offline" for r in rows) == 0
    assert sum(r["fine_display"] == "local" for r in rows) == 40
    assert {r["event_id"] for r in rows if r["offshore_pilot"] != "none"} == CASES.keys()
    for row in rows:
        assert row["release"] == "withheld"
        assert (
            row["interactive"] == "true"
            or row["offline_point"] != "none"
            or row["event_id"] in CASES
        )
    data = json.loads((RESULT / "fine.json").read_text())
    assert len({v["sha256"] for v in data.values()}) == len(data) == 37
    for k, item in data.items():
        assert k == item["id"]
        assert item["coverage"]["both_finite_count"] == 42445


def test_independent_forcing_residuals() -> None:
    stats = json.loads((STORY / "sift-pilot-v1/forcing.json").read_text())
    assert len(stats) == 6
    assert {r["case"] for r in stats.values()} == set(CASES.values())
    assert all(
        r["slip_m"] == 1
        and 0 < r["rms_node_gap_m"] < r["maximum_absolute_gap_m"]
        and 0.98 < r["unweighted_node_correlation"] < 1
        for r in stats.values()
    )


def test_reject_unsafe_outputs(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        build(tmp_path, 0, 1)
    with pytest.raises(ValueError):
        build(LOCAL, 2, 2)


@pytest.mark.skipif(not (LOCAL / "first").is_dir(), reason="No retained local maps")
def test_map_replay(tmp_path: Path) -> None:
    review(LOCAL / "first", tmp_path)
    for f in ("events.csv", "fine.json"):
        assert (tmp_path / f).read_bytes() == (RESULT / f).read_bytes()


def test_solver_controls_and_fixed_thresholds() -> None:
    for case in CASES.values():
        base = STORY / "sift-wave-v1"
        ref = json.loads((base / f"{case}.json").read_text())
        for variant in ("resolution", "product", "time"):
            stem = case if variant == "resolution" else f"{case}-{variant}"
            result = json.loads((base / f"{stem}.json").read_text())
            assert result["variant"] == variant
            for key in (
                "dtopo_sha256",
                "bounds_deg_e_n",
                "slip_m",
                "solver_sha256",
                "units_si_deg",
                "origin",
            ):
                assert result[key] == ref[key]
            assert (result["topo_sha256"] == ref["topo_sha256"]) == (variant != "product")
            assert result["target_cfl"] == (0.375 if variant == "time" else 0.75)
            assert result["thresholds_abs_m"] == [0.01, 0.05]
            for probe in result["comparisons"].values():
                ok = probe["normalized_linf"] <= 0.2 and all(
                    a is not None and b is not None and abs(a - b) <= 60
                    for a, b in probe["first_crossings_s"]
                )
                assert ok == (probe["status"] == "within pilot tolerances")
