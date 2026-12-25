"""Verify separate alternatives without depending on private fields or relief tiles."""

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from analysis.story.bathymetry import BathymetryGrid, FloatArray
from scripts.story import build_grid_alternatives as alt
from scripts.story.export_grid_pairs import COAST, HORIZON, RECORD, SPREAD, VALID, Sample
from scripts.story.retain_travel import digest


def test_coastal_probes_use_containing_block_without_interpolation() -> None:
    # Each 0.55-degree stratum point falls inside a 4′ pixel, away from its centre.
    lon = -180 + (np.arange(5400, dtype=float) + 0.5) / 15
    lat = -90 + (np.arange(2700, dtype=float) + 0.5) / 15
    cols = np.broadcast_to(np.arange(len(lon), dtype=float), (len(lat), len(lon)))
    rows = np.broadcast_to(np.arange(len(lat), dtype=float)[:, None], cols.shape)
    grid = BathymetryGrid(lon, lat, np.broadcast_to(-1.0, cols.shape))
    x = alt.sample_probes(grid, cols)
    y = alt.sample_probes(grid, rows)
    assert x.shape == y.shape == (64800,)
    np.testing.assert_array_equal(x, np.tile(np.arange(360) * 15 + 8, 180))
    np.testing.assert_array_equal(y, np.repeat(np.arange(180) * 15 + 8, 360))
    assert lon[8] != pytest.approx(-179.45, abs=1e-10)


def test_fine_rejects_finite_times_across_a_closed_barrier(monkeypatch: pytest.MonkeyPatch) -> None:
    grid = BathymetryGrid(
        np.arange(4, dtype=float),
        np.arange(2, dtype=float),
        np.array([[-5.0, 1.0, -5.0, 1.0], [-5.0, 1.0, -5.0, 1.0]]),
    )

    def invalid_solve(
        grid: BathymetryGrid, row: int, col: int, method: str, *, periodic: bool
    ) -> FloatArray:
        assert method == "fmm" and periodic
        field = np.where(grid.elevation_m < 0, 1.0, np.inf)
        field[row, col] = 0.0
        return field

    monkeypatch.setattr(alt, "solve", invalid_solve)
    with pytest.raises(ValueError, match="connectivity"):
        alt.solve_fine(grid, (0, 0))


@pytest.mark.parametrize("kind", ["fine", "coastal"])
def test_native_control_is_independent_of_selected_product_and_horizon(kind: str) -> None:
    def sampled(seconds: list[float], depth: float) -> alt.Measured:
        display = Sample(np.array(seconds), np.full(5, depth), np.zeros(5, dtype=np.uint8))
        return alt.Measured(display, np.full(64800, seconds[0]), "receipt", {})

    native = sampled([108000.0, 100.0, 100.0, 108000.0, 100.0], 10.0)
    gebco = sampled([111600.0, 3700.01, 100.0, 108000.0, 100.0], 20.0)
    gebco.display.state[4] = COAST
    chosen = sampled([108000.0, 100.0, 3700.01, 108000.01, 100.0], 500.0)
    selected = {"etopo": native, "gebco": gebco, alt.PAIRS[kind][1]: chosen}
    payload, stats = alt.comparison(kind, selected, np.zeros(5, dtype=bool))
    decoded = np.frombuffer(payload, dtype=RECORD)
    assert decoded["state"].tolist() == [VALID, SPREAD, SPREAD, HORIZON, COAST]
    assert decoded["b_depth_m"].tolist() == [500, 0, 0, 0, 0]
    assert stats["both_finite_count"] == 64800 and stats["display_valid"] == 1


def test_alternative_index_preserves_component_clocks_and_holds() -> None:
    index_path = alt.SUMMARY / "index.json"
    index = json.loads(index_path.read_bytes())
    assert index_path.stat().st_size < 128 * 1024
    assert index["gebco2_manifest_sha256"] == alt.FINE_PIN
    assert index["component_sha256"] == digest(alt.COMPONENTS)
    assert index["coastal_sha256"] == digest(alt.COASTAL)
    seen = [event["id"] for event in index["events"]]
    assert seen == sorted(alt.SCENARIOS | alt.SCALE_HOLDS)
    prior = json.loads(alt.COMPONENTS.read_bytes())
    catalog = {
        c["id"]: c
        for group in prior["groups"]
        for c in group["components"]
        if c["component_scenario_authorized"]
    }
    coast = json.loads(alt.COASTAL.read_bytes())["events"]
    coverage = alt.SUMMARY / "coverage.csv"
    assert index["coverage"]["sha256"] == digest(coverage)
    with coverage.open(encoding="utf-8", newline="") as handle:
        table = list(csv.DictReader(handle))
    rows = {(r["event_id"], r["pair"]): r for r in table}
    assert len(table) == len(rows) == 13
    for event in index["events"]:
        eid = event["id"]
        pairs = event["pairs"]
        if eid in catalog:
            assert event["component_only"] is True
            assert event["origin_utc"] == catalog[eid]["catalog_origin_utc"]
            assert pairs.keys() == {"product", "scale", "source", "bathymetry"}
            reference = catalog[eid]["point_scenario"]["pairs"]
            for key, pair in reference.items():
                expected = pair["unfiltered_probes"] | pair["d034_projected_counts"]
                assert all(rows[eid, key][k] == str(v) for k, v in expected.items())
            assert int(rows[eid, "bathymetry"]["both_finite_count"]) == 42093
        else:
            assert event["component_only"] is False
            assert event["origin_utc"] == coast[eid]["epicentre"]["origin_utc"]
            assert event["fields"]["gebco2"]["seed"] == {
                **event["fields"]["etopo"]["seed"],
                "elevation_m": event["fields"]["gebco2"]["seed"]["elevation_m"],
            }
            assert int(rows[eid, "fine"]["both_finite_count"]) == 42445
            if coast[eid]["status"] == "compared":
                assert pairs.keys() == {"coastal", "fine"}
                assert all(rows[eid, "coastal"][k] == str(v) for k, v in coast[eid]["pair"].items())
            else:
                assert pairs.keys() == {"fine"}
                assert event["holds"] == {"coastal": "source_block_mixed"}
        for key, meta in pairs.items():
            assert meta["file"] == f"{eid}.{key}.bin"
            assert meta["byte_length"] == 1720 * 850 * 14
            assert sum(meta["state_counts"].values()) == 1720 * 850
            assert meta["state_counts"]["valid"] == int(rows[eid, key]["display_valid"]) > 0
            assert int(rows[eid, key]["shown_60m_post_d034"]) == int(
                rows[eid, key]["display_valid"]
            )


def test_existing_output_rejected_before_source_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(alt, "INTERIM", tmp_path)
    monkeypatch.setattr(alt, "ROOT", tmp_path)
    monkeypatch.setattr(alt, "SUMMARY", tmp_path / "summary")
    (tmp_path / "summary").mkdir()
    path = tmp_path / "summary/index.json"
    path.write_bytes(b"immutable")
    with pytest.raises(ValueError, match="fresh"):
        alt.build(tmp_path)
    assert path.read_bytes() == b"immutable"


def test_failed_publication_allows_retry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(alt, "ROOT", tmp_path)
    monkeypatch.setattr(alt, "INTERIM", tmp_path)
    monkeypatch.setattr(alt, "SUMMARY", tmp_path / "summary")

    def stage(path: Path) -> None:
        (path / "trial.bin").write_bytes(b"test")
        (path / "coverage.csv").touch()

    monkeypatch.setattr(alt, "export", stage)
    with pytest.raises(FileNotFoundError):
        alt.build(tmp_path)
    assert not (tmp_path / "approved").exists()
    assert not (tmp_path / "summary/coverage.csv").exists()
