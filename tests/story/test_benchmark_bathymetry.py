"""Synthetic controls for the offline published-line comparison."""

import json
from hashlib import sha256
from pathlib import Path

import numpy as np
import pytest

from analysis.story.bathymetry import BathymetryGrid
from scripts.story import benchmark_bathymetry as benchmark
from scripts.story import inspect_late_contours as late


def test_native_segments_are_subdivided_geodesically_across_the_dateline() -> None:
    samples = benchmark.sample_lines([[[179.96, 0.0], [-179.96, 0.0], [-179.96, 0.0]]])
    assert samples.lon.tolist() == pytest.approx([179.98, -179.98])
    assert samples.lat.tolist() == pytest.approx([0.0, 0.0])
    assert samples.length_m.tolist() == pytest.approx([4452.780, 4452.780], abs=0.001)


def test_residual_statistics_report_matched_length_not_vertex_frequency() -> None:
    values = np.array([-1.0, 3.0, 99.0, np.inf])
    lengths = np.array([9.0, 1.0, 4.0, 10.0])
    included = np.array([True, True, False, True])
    row = benchmark.residual_stats(values, lengths, included)
    assert row == {
        "sample_count_total": 4,
        "sample_count_valid": 2,
        "length_km_total": 0.024,
        "length_km_valid": 0.010,
        "signed_mean_min": -0.6,
        "mae_min": 1.2,
        "p90_absolute_min": 1.0,
    }
    empty = benchmark.residual_stats(values, lengths, ~np.isfinite(values))
    assert empty["sample_count_valid"] == 0
    assert empty["mae_min"] is None


def test_models_share_common_coverage_and_keep_empty_hours() -> None:
    pair = np.array([1.0, 1.0])
    control = benchmark.Control(
        "synthetic",
        0.0,
        0.0,
        benchmark.LineSamples(pair, pair, np.array([500.0, 1000.0])),
        np.array([1, 1]),
        frozenset({1}),
        {},
    )
    prediction = benchmark.Prediction(
        central={"first": np.array([61.0, 62.0]), "second": np.array([59.0, np.inf])},
        north={},
        coastal=np.array([True, True]),
    )
    by_hour, _ = benchmark.summarize(control, prediction)
    rows = {(row["hour"], row["method"], row["support"]): row for row in by_hour}
    assert rows[1, "first", "common"]["length_km_valid"] == 0.5
    assert rows[1, "first", "individual"]["length_km_valid"] == 1.5
    assert rows[1, "second", "common"]["signed_mean_min"] == -1.0
    assert rows[1, "first", "common"]["signed_mean_min"] == 1.0
    assert rows[30, "first", "common"]["coverage_status"] == "missing_hour"
    assert rows[30, "first", "common"]["mae_min"] is None


def test_late_regional_bins_wrap_longitude_and_keep_common_finite_support() -> None:
    control = benchmark.Control(
        "synthetic",
        0.0,
        0.0,
        benchmark.LineSamples(
            np.array([-179.0, 180.0, -179.0, 179.0, 179.0]),
            np.array([-0.01, -1.0, -1.0, 0.0, 0.0]),
            np.array([1000.0, 3000.0, 9000.0, 2000.0, 9000.0]),
        ),
        np.array([30, 30, 30, 30, 29]),
        frozenset({29, 30}),
        {},
    )
    prediction = benchmark.Prediction(
        central={
            late.METHOD: np.array([1790.0, 1820.0, 1890.0, 1830.0, 1890.0]),
            "baseline": np.array([0.0, 0.0, np.inf, 0.0, 0.0]),
        },
        north={},
        coastal=np.zeros(5, dtype=bool),
    )
    first, second = late.regional_rows(control, prediction)
    assert (first["west_deg"], first["south_deg"], first["sample_count"]) == (-180, -10, 2)
    assert first["length_km"] == 4
    assert first["signed_mean_min"] == 12.5
    assert first["mae_min"] == 17.5
    assert (second["west_deg"], second["south_deg"], second["sample_count"]) == (170, 0, 1)


def test_land_north_of_epicenter_is_excluded_without_relocation() -> None:
    xy = np.array([0.0])
    control = benchmark.Control(
        "synthetic",
        90.0,
        -10.0,
        benchmark.LineSamples(xy, xy, xy),
        np.array([1]),
        frozenset({1}),
        {},
    )
    grid = BathymetryGrid(
        np.array([-90.0, 90.0]),
        np.array([-45.0, 45.0]),
        np.array([[-4000.0, -4000.0], [-4000.0, 20.0]]),
    )
    row, central, north = benchmark.source_setup(grid, grid.elevation_m < 0, control, 10)
    assert central == (90.0, -10.0)
    assert north is None
    # Epicenter to pixel center: 35° due south on the 6,371 km sphere.
    assert row["central_offset_km"] == pytest.approx(3891.822, abs=0.001)
    assert row["north_status"] == "dry_or_nodata"


def test_debug_verifies_both_snapshots_without_opening_evaluation_geometry(tmp_path: Path) -> None:
    events_path = tmp_path / "events.json"
    debug = ("usp000exfn", "usp000f2ab")
    ids = debug + benchmark.CONTROL_GROUPS["evaluation"]
    events_path.write_text(
        json.dumps(
            {
                "events": [
                    dict(
                        event_id=event_id,
                        origin_time_utc=f"2000-01-{i:02d}T00:00:00Z",
                        layers={},
                        longitude=0.0,
                        latitude=0.0,
                    )
                    for i, event_id in enumerate(ids, 1)
                ]
            }
        ),
        encoding="utf-8",
    )
    geometry = {
        "type": "FeatureCollection",
        "features": [
            {
                "properties": {"HOURS": 1},
                "geometry": {"type": "LineString", "coordinates": [[0.0, 0.0], [0.02, 0.0]]},
            }
        ],
    }
    response = json.dumps(geometry).encode()
    digest = sha256(response).hexdigest()
    manifest: list[benchmark.Row] = []
    for event_id in ids:
        native = benchmark.NATIVE / f"{event_id}.geojson"
        raw = benchmark.RAW / "contours-v1" / f"{event_id}.geojson.json"
        manifest.append(
            dict(
                event_id=event_id,
                units="hours",
                coordinate_order="longitude, latitude",
                crs="EPSG:4326 requested from service",
                processed_path=str(native),
                local_path=str(raw),
                processed_sha256=digest,
                raw_sha256=digest,
                source_url="test",
                layer_id=1,
                layer_name="test",
            )
        )
        if event_id in debug:
            for path in (native, raw):
                (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
                (tmp_path / path).write_bytes(response)
    manifest_path = tmp_path / benchmark.NATIVE / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    assert [
        control.event_id for control in benchmark.load_controls(tmp_path, events_path, "debug")
    ] == list(debug)
    changed = tmp_path / str(manifest[0]["local_path"])
    changed.write_bytes(response.replace(b"0.02", b"0.01"))
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        benchmark.load_controls(tmp_path, events_path, "debug")
    manifest[0]["raw_sha256"] = sha256(changed.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="geometry differs"):
        benchmark.load_controls(tmp_path, events_path, "debug")
