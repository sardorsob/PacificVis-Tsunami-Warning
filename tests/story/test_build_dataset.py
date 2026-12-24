import csv
import json
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest

from analysis.story.arrivals_export import ACCOUNTING_KEYS, INPUTS, LITERALS
from analysis.story.display_records import RELEASE
from scripts.story import build_dataset

ORIGIN = "2010-03-22T00:00:00Z"
ARRIVALS = "story-arrivals-v2/test-event.json"


def _write(source: Path, relative: str, value: object) -> dict[str, Any]:
    path = source / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(value).encode()
    path.write_bytes(raw)
    return {"path": relative, "bytes": len(raw), "sha256": sha256(raw).hexdigest()}


def _pin_index(source: Path, index: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    pin = _write(source, "events.json", index)
    monkeypatch.setattr(build_dataset, "INDEX_SHA256", pin["sha256"])


@pytest.fixture
def served(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, dict[str, Any]]:
    source = tmp_path / "served"
    document = {
        **LITERALS,
        "event_id": "test-event",
        "origin_time_utc": ORIGIN,
        "config_sha256": "0" * 64,
        "input_fingerprints": [{"path": p, "sha256": "0" * 64} for p in sorted(INPUTS)],
        "places": [{
            "site_id": "site", "label": "A, coast", "position_status": "source_position",
            "latitude": 22.5, "longitude": -180.0, "x": 100, "y": 20,
            "distance_km": 0.0, "ruler_minutes": 0.0, "record": None,
        }],
        "reports": [{
            "report_id": "ncei:1", "source": "ncei", "site_id": "site",
            "place_text": "A, coast", "gauge_kind": "tide_gauge", "reported_minutes": 17.0,
            "reported_origin": "ncei_native", "reported_utc": None, "reported_text": None,
            "origin_offset_seconds": -5.0, "estimate_minutes": None, "estimate_utc": None,
            "estimate_text": None, "reported_minus_estimate_minutes": None,
            "reported_minus_ruler_minutes": 17.0, "source_flags": ["doubtful"],
            "source_id": "ncei", "source_sha256": "1" * 64,
        }],
        "accounting": dict.fromkeys(ACCOUNTING_KEYS, 0) | {
            "ncei_records": 1, "ncei_reported_durations": 1, "ncei_durations_with_position": 1,
            "reports": 1, "places": 1,
        },
    }
    index = {
        "schema_version": "2",
        "evidence_state": "internal_descriptive_only",
        "default_event_id": "test-event",
        "basemap": _write(source, "basemap-v1/coastline.json", {}),
        "events": [{
            "event_id": "test-event", "label": "Synthetic", "origin_time_utc": ORIGIN,
            "latitude": 22.5, "longitude": -180, "magnitude": 7.5, "magnitude_type": "mw",
            "x": 100, "y": 20, "records": None, "layers": None,
            "arrivals": _write(source, ARRIVALS, document),
            "counts": {
                "ncei_reported": 1, "ntwc_pairs": 0, "ntwc_pairs_with_position": 0,
                "ntwc_reported": 0, "stations": 0,
                "reported_per_hour": {"ncei": [1] + [0] * 29, "ntwc": [0] * 30},
            },
        }],
    }
    _pin_index(source, index, monkeypatch)
    dictionary = tmp_path / "dictionary.md"
    dictionary.write_text("# Dictionary\n", encoding="utf-8")
    monkeypatch.setattr(build_dataset, "DICTIONARY", dictionary)
    return source, index


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def test_publish_source_faithful_package(
    served: tuple[Path, dict[str, Any]], tmp_path: Path,
) -> None:
    source, _ = served
    destination = tmp_path / "dataset"
    build_dataset.build(source, destination)
    event, = _rows(destination / "events.csv")
    assert (event["event_id"], event["has_arrivals"], event["ncei_reported"]) == (
        "test-event", "true", "1",
    )
    report, = _rows(destination / "reports.csv")
    assert (report["reported_origin"], report["origin_offset_seconds"]) == ("ncei_native", "-5.0")
    assert report["source_flags"] == '["doubtful"]'
    assert report["reported_utc"] == ""
    assert "reported_minus_ruler_minutes" not in report
    place, = _rows(destination / "places.csv")
    assert place == {
        "event_id": "test-event", "site_id": "site", "label": "A, coast",
        "position_status": "source_position", "latitude": "22.5", "longitude": "-180.0",
        "distance_km": "0.0", "record_station_id": "", "record_link": "",
    }
    manifest = json.loads((destination / "manifest.json").read_bytes())
    assert manifest["evidence_state"] == "internal_descriptive_only"
    assert manifest["counts"] == {"events": 1, "reports": 1, "places": 1, "stations": 0,
                                  "coverage": 0}
    assert (destination / "DATA_DICTIONARY.md").read_bytes() == b"# Dictionary\n"
    assert set(p["path"] for p in manifest["inputs"]) == {
        "events.json", ARRIVALS, "basemap-v1/coastline.json",
    }
    assert [p["path"] for p in manifest["outputs"]] == [
        "DATA_DICTIONARY.md", "coverage.json", "events.csv", "places.csv", "reports.csv",
        "stations.csv",
    ]
    for output in manifest["outputs"]:
        data = (destination / output["path"]).read_bytes()
        assert (output["bytes"], output["sha256"]) == (len(data), sha256(data).hexdigest())


def test_build_is_deterministic_and_does_not_replace_existing(
    served: tuple[Path, dict[str, Any]], tmp_path: Path,
) -> None:
    source, _ = served
    first = build_dataset.build(source, tmp_path / "first")
    second = build_dataset.build(source, tmp_path / "second")
    assert {p.name: p.read_bytes() for p in first.iterdir()} == {
        p.name: p.read_bytes() for p in second.iterdir()
    }
    with pytest.raises(FileExistsError):
        build_dataset.build(source, first)


@pytest.mark.parametrize("relative", ["events.json", ARRIVALS])
def test_hash_mismatch_precedes_json_parse(
    served: tuple[Path, dict[str, Any]], tmp_path: Path, relative: str,
) -> None:
    source, _ = served
    (source / relative).write_bytes(b"not JSON")
    destination = tmp_path / "dataset"
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        build_dataset.build(source, destination)
    assert not destination.exists()


@pytest.mark.parametrize("variant", ["event", "origin", "counts", "site", "duplicate", "traversal"])
def test_reject_semantically_invalid_pinned_input(
    served: tuple[Path, dict[str, Any]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    variant: str,
) -> None:
    source, index = served
    event = index["events"][0]
    data = json.loads((source / ARRIVALS).read_bytes())
    if variant == "event":
        data["event_id"] = "other"
    elif variant == "origin":
        data["origin_time_utc"] = "2010-03-22T00:01:00Z"
    elif variant == "counts":
        event["counts"]["ncei_reported"] = 2
    elif variant == "site":
        data["reports"][0]["site_id"] = "missing"
    elif variant == "duplicate":
        data["reports"].append(data["reports"][0])
    event["arrivals"] = _write(source, ARRIVALS, data)
    if variant == "traversal":
        event["arrivals"]["path"] = "../" + ARRIVALS
    _pin_index(source, index, monkeypatch)
    messages = {
        "event": "event or origin mismatch", "origin": "event or origin mismatch",
        "counts": "event counts mismatch", "site": "report names no listed place",
        "duplicate": "report IDs must be unique", "traversal": "arrivals.path",
    }
    destination = tmp_path / "dataset"
    with pytest.raises(ValueError, match=messages[variant]):
        build_dataset.build(source, destination)
    assert not destination.exists()


@pytest.mark.parametrize("symlink_at", ["asset", "directory", "destination", "destination_parent"])
def test_refuse_redirected_paths(
    served: tuple[Path, dict[str, Any]], tmp_path: Path, symlink_at: str,
) -> None:
    source, _ = served
    destination = tmp_path / "dataset"
    if symlink_at in {"asset", "directory"}:
        path = source / ARRIVALS
        if symlink_at == "directory":
            path = path.parent
        redirected = path.rename(tmp_path / path.name)
        path.symlink_to(redirected)
    elif symlink_at == "destination":
        destination.symlink_to(tmp_path / "nonexistent")
    else:
        destination.symlink_to(source)
        destination /= "nested"
    with pytest.raises(ValueError, match="redirected path"):
        build_dataset.build(source, destination)
    assert not (tmp_path / "nonexistent").exists()
    assert not (source / "nested").exists()


@pytest.mark.parametrize("mismatch", [None, "too_far", "missing_station"])
def test_link_must_match_current_pinned_catalog_and_keeps_historical_digest(
    served: tuple[Path, dict[str, Any]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    mismatch: str | None,
) -> None:
    source, index = served
    event = index["events"][0]
    bundle = "records-test-v1"
    path = f"{bundle}/manifest.json"
    asset = _write(source, f"{bundle}/stations/gauge.csv.gz", None)
    asset.update(path="stations/gauge.csv.gz", content_encoding="gzip")
    geometry = _write(source, f"{bundle}/geometry.json", {})
    geometry.update(path="geometry.json", content_encoding="identity")
    manifest = _write(source, path, {
        "bundle_id": bundle,
        "event": {
            "event_id": "test-event", "origin_time_utc": ORIGIN,
            "latitude": 22.5, "longitude": -180,
        },
        "schema_version": "2",
        "evidence_state": "internal_descriptive_only",
        "release": RELEASE,
        "geometry_path": "geometry.json",
        "assets": [geometry, asset],
        "stations": [{
            "station_id": "gauge", "name": "Gauge",
            "latitude": 22.6 if mismatch == "too_far" else 22.5,
            "longitude": -180.0, "units": "m", "vertical_datum": "MLLW", "rows": 1,
            "display_station_key": "coops:gauge", "product": "archive_window",
            "source": {"source_id": "source", "sha256": "9" * 64},
            "coverage_rule_id": "synthetic", "coverage_fraction": 0.5,
            "longest_supported_minutes": 2,
        }],
        "accounting": {"station_count": 1, "rows": 1},
        "window": {
            "id": "display", "label": "Display", "start_utc": ORIGIN, "end_utc_exclusive": ORIGIN,
        },
    })
    event["records"] = {
        "bundle_id": bundle, "manifest_sha256": manifest["sha256"],
        "manifest_bytes": manifest["bytes"],
    }
    event["counts"]["stations"] = 1
    arrivals = json.loads((source / ARRIVALS).read_bytes())
    historic = {"path": f"app/demo-public/data/{path}", "sha256": "3" * 64}
    arrivals["input_fingerprints"] = sorted(
        [*arrivals["input_fingerprints"], historic], key=lambda fp: fp["path"],
    )
    arrivals["places"][0]["record"] = {
        "station_id": "absent" if mismatch == "missing_station" else "gauge",
        "link": "within_1km",
    }
    event["arrivals"] = _write(source, ARRIVALS, arrivals)
    _pin_index(source, index, monkeypatch)
    destination = tmp_path / "dataset"
    if mismatch:
        with pytest.raises(ValueError, match="station link mismatch"):
            build_dataset.build(source, destination)
        assert not destination.exists()
        return
    build_dataset.build(source, destination)
    place, = _rows(destination / "places.csv")
    assert (place["record_station_id"], place["record_link"]) == ("gauge", "within_1km")
    output = json.loads((destination / "manifest.json").read_bytes())
    assert output["historical_records_fingerprints"] == [{
        "event_id": "test-event", "path": path,
        "historical_sha256": "3" * 64, "current_sha256": manifest["sha256"],
    }]


def test_refuse_vite_public_output(
    served: tuple[Path, dict[str, Any]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source, _ = served
    monkeypatch.setattr(build_dataset, "ROOT", tmp_path)
    (tmp_path / "public").mkdir()
    destination = tmp_path / "public" / "dataset"
    with pytest.raises(ValueError, match="outside served"):
        build_dataset.build(source, destination)
    assert not destination.exists()
