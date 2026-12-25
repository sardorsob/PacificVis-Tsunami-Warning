import csv
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest


def write_snapshot(folder: Path) -> str:
    folder.mkdir()
    tables = {
        "events": (
            "event_id label origin_time_utc latitude longitude magnitude magnitude_type "
            "has_arrivals has_records has_layers ntwc_pairs ntwc_pairs_with_position "
            "ntwc_reported ncei_reported stations reported_per_hour",
            [
                ["001", "Tōhoku fixture", "2011-03-11T05:46:24Z", "38", "142", "9", "mww",
                 "true", "true", "false", "1", "0", "1", "1", "2", '{"ntwc":[1],"ncei":[1]}'],
                ["002", "Empty event", "2011-03-11T05:46:24Z", "0", "0", "7", "mww",
                 "true", "false", "false", "0", "0", "0", "0", "0", '{"ntwc":[0],"ncei":[0]}'],
            ],
        ),
        "reports": (
            "event_id report_id source site_id place_text gauge_kind reported_minutes "
            "reported_origin reported_utc reported_text origin_offset_seconds estimate_minutes "
            "estimate_utc estimate_text reported_minus_estimate_minutes source_flags "
            "source_id source_sha256",
            [
                ["001", "r1", "ntwc", "", "Unplaced", "unknown", "0", "usgs_reviewed",
                 "2011-03-11T05:46:24Z", "05:46", "", "0", "2011-03-11T05:46:24Z", "05:46",
                 "0", '["fixture"]', "capture-a", "a" * 64],
                ["001", "r2", "ncei", "009", "Test gauge", "tide_gauge", "-0.5", "ncei_native",
                 "", "", "-1.2", "", "", "", "", "[]", "capture-b", "b" * 64],
                ["001", "r3", "ntwc", "", "Estimate only", "unknown", "", "",
                 "", "", "", "1820", "", "published estimate", "", "[]", "capture-a", "a" * 64],
            ],
        ),
        "places": (
            "event_id site_id label position_status latitude longitude distance_km "
            "record_station_id record_link",
            [["001", "009", "Test gauge", "source_position", "0", "-179.5", "0", "046",
              "within_1km"]],
        ),
        "stations": (
            "event_id station_id records_schema_version name latitude longitude horizontal_datum "
            "units vertical_reference rows product products sources",
            [
                ["001", "045", "1", "DART fixture", "1", "2", "unknown", "m water column",
                 "unknown", "6", "", '[{"available":true,"key":"raw_value"}]', "[]"],
                ["001", "046", "2", "Coast fixture", "0", "-179.5", "unknown", "m", "MLLW",
                 "5", "archive_window", "", '[{"source_id":"capture-b"}]'],
            ],
        ),
    }
    for name, (fields, rows) in tables.items():
        with (folder / f"{name}.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(fields.split())
            writer.writerows(rows)
    coverage = [
        {"event_id": "001", "station_id": "045", "records_schema_version": "1",
         "support": [{"strict_coverage": None}], "coverage_spans": [], "gap_blocks": []},
        {"event_id": "001", "station_id": "046", "records_schema_version": "2",
         "coverage_fraction": 0, "longest_supported_minutes": 0, "window": {"id": "display"}},
    ]
    (folder / "coverage.json").write_text(json.dumps(coverage), encoding="utf-8")
    (folder / "DATA_DICTIONARY.md").write_text("# Fixture contract\n", encoding="utf-8")
    return _pin(folder)


def _pin(folder: Path) -> str:
    manifest: dict[str, Any] = {
        "schema_version": "1",
        "dataset_version": "story-dataset-v1",
        "evidence_state": "internal_descriptive_only",
        "restrictions": {"public_release_allowed": False, "arrival_comparison_allowed": False},
        "counts": {"events": 2, "reports": 3, "places": 1, "stations": 2, "coverage": 2},
        "outputs": [],
    }
    for path in sorted(folder.iterdir()):
        if path.name != "manifest.json":
            raw = path.read_bytes()
            manifest["outputs"].append(
                {"path": path.name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
            )
    raw = json.dumps(manifest).encode()
    (folder / "manifest.json").write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


@pytest.fixture
def snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from pipeline import atlas_dataset

    folder = tmp_path.resolve() / "snapshot"
    digest = write_snapshot(folder)
    monkeypatch.setattr(atlas_dataset, "V1_DATASET_DIR", folder)
    monkeypatch.setattr(atlas_dataset, "V1_MANIFEST_SHA256", digest)
    return folder


def test_loads_reviewed_snapshot(snapshot: Path) -> None:
    from pipeline import atlas_dataset

    assert atlas_dataset.load("v1").describe()["counts"] == {
        "events": 2, "reports": 3, "places": 1, "stations": 2, "coverage": 2
    }


def test_event_search_preserves_types_and_metadata(snapshot: Path) -> None:
    from pipeline import atlas_dataset

    atlas = atlas_dataset.load("v1")
    assert atlas.describe()["counts"]["reports"] == 3
    result = atlas.events("tOhOku")
    assert result["dataset_version"] == "story-dataset-v1"
    assert result["evidence_state"] == "internal_descriptive_only"
    assert result["restrictions"]["public_release_allowed"] is False
    assert result["total"] == 1
    first = result["rows"][0]
    assert first["event_id"] == "001"
    assert first["has_layers"] is False
    assert first["ntwc_pairs"] == 1
    assert first["reported_per_hour"] == {"ntwc": [1], "ncei": [1]}
    assert atlas.events("02")["rows"][0]["event_id"] == "002"
    assert atlas.events("absent")["rows"] == []


def test_pages_keep_native_report_clocks_and_order(snapshot: Path) -> None:
    from pipeline import atlas_dataset

    atlas = atlas_dataset.load("v1")
    assert atlas.reports("002")["total"] == 0
    with pytest.raises(ValueError) as exc:
        atlas.reports("private-token")
    assert "private-token" not in str(exc.value)
    ntwc = atlas.reports("001", "ntwc", limit=1)
    assert (ntwc["total"], ntwc["limit"], ntwc["offset"]) == (2, 1, 0)
    first = ntwc["rows"][0]
    assert first["site_id"] is None
    assert first["reported_minutes"] == first["reported_minus_estimate_minutes"] == 0
    assert first["reported_origin"] == "usgs_reviewed"
    assert first["source_flags"] == ["fixture"]
    assert atlas.reports("001", "ntwc", offset=1)["rows"][0]["estimate_minutes"] == 1820
    assert atlas.reports("001", "ntwc", offset=2)["rows"] == []
    ncei = atlas.reports("001", "ncei")["rows"][0]
    assert ncei["reported_utc"] is None and ncei["estimate_minutes"] is None
    assert ncei["reported_origin"] == "ncei_native"
    assert ncei["reported_minutes"] == -0.5 and ncei["origin_offset_seconds"] == -1.2


def test_station_and_place_keys_preserve_native_coverage(snapshot: Path) -> None:
    from pipeline import atlas_dataset

    atlas = atlas_dataset.load("v1")
    place = atlas.places("001")["rows"][0]
    assert (place["site_id"], place["record_station_id"], place["longitude"]) == (
        "009", "046", -179.5
    )
    stations = atlas.stations("001", 1, 1)
    assert stations["total"] == 2
    assert stations["rows"][0]["records_schema_version"] == "2"
    assert stations["rows"][0]["products"] is None
    assert stations["rows"][0]["sources"] == [{"source_id": "capture-b"}]
    for row in json.loads((snapshot / "coverage.json").read_bytes()):
        assert atlas.coverage("001", row["station_id"])["coverage"] == row
    with pytest.raises(ValueError):
        atlas.coverage("002", "045")


def test_validation_rejects_out_of_range_and_wrong_types(snapshot: Path) -> None:
    from pipeline import atlas_dataset

    atlas = atlas_dataset.load("v1")
    for limit, offset in [(True, 0), (0, 0), (51, 0), (1, True), (1, -1)]:
        with pytest.raises(ValueError):
            atlas.places("001", limit=limit, offset=offset)
    with pytest.raises(ValueError):
        atlas.reports("001", "NTWC")
    with pytest.raises(ValueError):
        atlas.events("a" * 1000)


@pytest.mark.parametrize("name", ["manifest.json", "reports.csv", "DATA_DICTIONARY.md"])
def test_rejects_changed_bytes(snapshot: Path, name: str) -> None:
    from pipeline import atlas_dataset

    path = snapshot / name
    raw = path.read_bytes()
    path.write_bytes(bytes([raw[0] ^ 1]) + raw[1:])
    with pytest.raises(ValueError) as exc:
        atlas_dataset.load("v1")
    assert str(snapshot) not in str(exc.value)


def test_rejects_missing_or_symlinked_file(snapshot: Path) -> None:
    from pipeline import atlas_dataset

    path = snapshot / "events.csv"
    moved = path.rename(snapshot.parent / path.name)
    with pytest.raises(ValueError) as exc:
        atlas_dataset.load("v1")
    assert str(snapshot) not in str(exc.value)
    path.symlink_to(moved)
    with pytest.raises(ValueError):
        atlas_dataset.load("v1")


def test_rejects_symlinked_parent(snapshot: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from pipeline import atlas_dataset

    alias = snapshot.parent / "alias"
    alias.symlink_to(snapshot.parent, target_is_directory=True)
    monkeypatch.setattr(atlas_dataset, "V1_DATASET_DIR", alias / snapshot.name)
    with pytest.raises(ValueError):
        atlas_dataset.load("v1")


def test_rejects_invalid_typed_cell_in_verified_bytes(
    snapshot: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pipeline import atlas_dataset

    path = snapshot / "events.csv"
    path.write_bytes(path.read_bytes().replace(b",true,", b",private-token,", 1))
    monkeypatch.setattr(atlas_dataset, "V1_MANIFEST_SHA256", _pin(snapshot))
    with pytest.raises(ValueError) as exc:
        atlas_dataset.load("v1")
    assert "private-token" not in str(exc.value)


@pytest.mark.parametrize("key,value", [("bytes", 999_999), ("path", "../private-token")])
def test_rejects_bad_output_entries_even_with_a_matching_manifest_pin(
    snapshot: Path, monkeypatch: pytest.MonkeyPatch, key: str, value: int | str
) -> None:
    from pipeline import atlas_dataset

    path = snapshot / "manifest.json"
    manifest = json.loads(path.read_bytes())
    manifest["outputs"][0][key] = value
    raw = json.dumps(manifest).encode()
    path.write_bytes(raw)
    monkeypatch.setattr(atlas_dataset, "V1_MANIFEST_SHA256", hashlib.sha256(raw).hexdigest())
    with pytest.raises(ValueError) as exc:
        atlas_dataset.load("v1")
    assert "private-token" not in str(exc.value)
