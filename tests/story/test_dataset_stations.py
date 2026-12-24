"""Station catalog extraction from synthetic index-pinned records."""

import hashlib
import json
from typing import Any

import pytest

from analysis.story.dataset_stations import station_catalog
from analysis.story.demo_export import COLUMNS
from analysis.story.display_records import RELEASE

IDENTITY = {
    "event_id": "synthetic",
    "origin_time_utc": "2011-03-11T05:46:24Z",
    "latitude": 38.0,
    "longitude": 142.0,
}
SOURCE = {"source_id": "source-a", "sha256": "a" * 64, "url": "https://example.org/data"}
WINDOW = {
    "id": "display",
    "label": "Display",
    "start_utc": "2011-03-11T00:00:00Z",
    "end_utc_exclusive": "2011-03-12T00:00:00Z",
}
SUPPORT = {
    "station_id": "gauge",
    "window_id": "source_full",
    "start_utc": "2011-03-11T00:00:00Z",
    "end_utc_exclusive": "2011-03-12T00:00:00Z",
    "support_kind": "coastal_exact_grid",
    "accepted_sample_n": 1,
}
GAP = {"station_id": "gauge", "window_id": "source_full", "status": "source_blank"}


def _catalog(
    event: dict[str, Any], files: dict[str, bytes]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    def read(path: str, digest: str, size: int) -> bytes:
        data = files[path]
        if (hashlib.sha256(data).hexdigest(), len(data)) != (digest, size):
            raise ValueError("pin mismatch")
        return data

    return station_catalog(event, read)


def _pin(data: bytes) -> dict[str, Any]:
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def _fixture(schema: str) -> tuple[dict[str, Any], dict[str, bytes], dict[str, Any]]:
    station = {
        "station_id": "gauge",
        "name": "Synthetic gauge",
        "latitude": 17.4,
        "longitude": -120.2,
        "units": "m",
        "source": SOURCE,
    }
    bundle = "synthetic-records"
    geometry = {"path": "geometry.json", **_pin(b"geometry is not a station")}
    if schema == "1":
        relative = "stations/gauge.json"
        data = json.dumps(
            {
                "schema_version": "1",
                "station_id": "gauge",
                "columns": COLUMNS,
                "rows": [["not exported"] * len(COLUMNS)],
                "support": [SUPPORT],
                "coverage_spans": [GAP],
                "gap_blocks": [GAP],
            }
        ).encode()
        station |= {
            "horizontal_datum": "unknown",
            "vertical_reference": "STND",
            "observation_count": 1,
            "source_id": "source-a",
            "products": [
                {"key": "raw_value", "label": "Water level", "units": "m", "available": True}
            ],
        }
        supplement = {
            "windows": [{"id": "source_full", "label": "Full record"}],
            "accounting": {
                "station_count": 1,
                "source_observation_count": 1,
                "exported_observation_count": 1,
                "rejected_observation_count": 0,
            },
        }
        release = {**RELEASE, "release_id": "tohoku-descriptive-v1"}
        asset = {"path": relative, **_pin(data)}
    else:
        relative, data = "stations/gauge.csv.gz", b"opaque verified bytes"
        station |= {
            "display_station_key": "coops:gauge",
            "vertical_datum": "MLLW",
            "product": "archive_window",
            "rows": 12,
            "sources": [SOURCE, {"source_id": "source-b", "sha256": "b" * 64, "url": None}],
            "coverage_fraction": 0.5,
            "coverage_rule_id": "coverage_v1",
            "longest_supported_minutes": 8.0,
        }
        supplement = {
            "window": WINDOW,
            "accounting": {"rows": 12, "station_count": 1},
        }
        release = RELEASE.copy()
        geometry["content_encoding"] = "identity"
        asset = {"path": relative, **_pin(data), "content_encoding": "gzip"}
    manifest = {
        "bundle_id": bundle,
        "schema_version": schema,
        "exporter_version": "1",
        "evidence_state": "internal_descriptive_only",
        "event": IDENTITY.copy(),
        "release": release,
        "stations": [station],
        "assets": [geometry, asset],
        "geometry_path": "geometry.json",
        **supplement,
    }
    event = {
        **IDENTITY,
        "counts": {"stations": 1},
        "records": {"bundle_id": bundle},
    }
    files = {f"{bundle}/{relative}": data}
    _pin_manifest(event, files, manifest)
    return event, files, manifest


def _pin_manifest(
    event: dict[str, Any], files: dict[str, bytes], manifest: dict[str, Any]
) -> None:
    data = json.dumps(manifest).encode()
    event["records"].update(
        manifest_sha256=hashlib.sha256(data).hexdigest(),
        manifest_bytes=len(data),
    )
    files["synthetic-records/manifest.json"] = data


def test_no_bundle_reads_nothing() -> None:
    assert _catalog({"records": None, "counts": {"stations": 0}}, {}) == ([], [])


def test_schema_one_projects_support_but_not_observations() -> None:
    event, files, _ = _fixture("1")
    stations, coverage = _catalog(event, files)
    assert coverage == [
        {
            "event_id": "synthetic",
            "station_id": "gauge",
            "records_schema_version": "1",
            "support": [SUPPORT],
            "coverage_spans": [GAP],
            "gap_blocks": [GAP],
        }
    ]
    assert stations[0]["rows"] == 1
    assert stations[0]["source_id"] == "source-a"
    assert stations[0]["vertical_reference"] == "STND"
    assert stations[0]["products"][0]["key"] == "raw_value"
    assert stations[0]["sources"] == [{"source_id": "source-a", "sha256": "a" * 64}]
    assert "not exported" not in str((stations, coverage))


def test_schema_two_preserves_all_joined_sources_and_display_coverage() -> None:
    event, files, _ = _fixture("2")
    stations, coverage = _catalog(event, files)
    assert stations == [
        {
            "event_id": "synthetic",
            "station_id": "gauge",
            "records_schema_version": "2",
            "display_station_key": "coops:gauge",
            "name": "Synthetic gauge",
            "latitude": 17.4,
            "longitude": -120.2,
            "horizontal_datum": "unknown",
            "units": "m",
            "vertical_reference": "MLLW",
            "rows": 12,
            "product": "archive_window",
            "products": None,
            "sources": [
                {"source_id": "source-a", "sha256": "a" * 64},
                {"source_id": "source-b", "sha256": "b" * 64},
            ],
        }
    ]
    assert coverage == [
        {
            "event_id": "synthetic",
            "station_id": "gauge",
            "records_schema_version": "2",
            "window": WINDOW,
            "coverage_fraction": 0.5,
            "coverage_rule_id": "coverage_v1",
            "longest_supported_minutes": 8.0,
        }
    ]


@pytest.mark.parametrize("schema", ["1", "2"])
def test_each_station_asset_must_match_its_pin(schema: str) -> None:
    event, files, manifest = _fixture(schema)
    path = manifest["assets"][1]["path"]
    files[f"synthetic-records/{path}"] += b"corrupt"
    with pytest.raises(ValueError, match="pin mismatch"):
        _catalog(event, files)


@pytest.mark.parametrize(
    ("fault", "match"),
    [
        ("release", "release"),
        ("identity", "event"),
        ("duplicate", "duplicate"),
        ("accounting", "accounting"),
        ("asset", "assets"),
    ],
)
def test_rejects_inconsistent_pin_verified_manifest(fault: str, match: str) -> None:
    event, files, manifest = _fixture("2")
    if fault == "release":
        manifest["release"]["arrival_comparison_allowed"] = 0
    elif fault == "identity":
        manifest["event"]["event_id"] = "other"
    elif fault == "duplicate":
        manifest["stations"].append(manifest["stations"][0])
    elif fault == "accounting":
        manifest["accounting"]["rows"] += 1
    else:
        manifest["assets"][1]["path"] = "stations/unrelated.csv.gz"
    _pin_manifest(event, files, manifest)
    with pytest.raises(ValueError, match=match):
        _catalog(event, files)
