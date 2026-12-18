"""Offline contract checks for the historical contour coverage audit."""

import csv
import json
from hashlib import sha256
from pathlib import Path

import pytest

from scripts.story.audit_contour_coverage import audit_contour_coverage


@pytest.fixture
def inputs(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    """Create the complete denominator without needing the local source cache."""
    events: list[dict[str, object]] = []
    entries: list[dict[str, object]] = []
    manifest: list[dict[str, str]] = []
    url = "https://www.tsunami.gov/previous.events/"

    def source(path: str, data: str, source_id: str, source_url: str) -> str:
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(data, encoding="utf-8")
        digest = sha256(target.read_bytes()).hexdigest()
        manifest.append(
            dict(
                source_id=source_id,
                url=source_url,
                sha256=digest,
                local_path=path,
                accessed_on="2026-10-31",
                license_or_terms="unreviewed",
            )
        )
        return digest

    source(
        "data/raw/ncei/ttt-contours-layer-inventory.json",
        json.dumps(
            {
                "layers": [
                    {"id": 19, "name": "2009/01/4 Within"},
                    {"id": 20, "name": "2009/01/5 Outside"},
                ]
            }
        ),
        "ncei-ttt-layer-inventory",
        "https://gis.ngdc.noaa.gov/arcgis/rest/services/ttt_contours/MapServer?f=pjson",
    )
    for i in reversed(range(49)):
        event_id = "usp000gs2d" if i == 0 else f"event-{i}"
        origin = "2009-01-03T19:43:47.000Z" if i == 0 else f"2019-01-03T19:{i:02}:00.000Z"
        events.append(
            dict(
                event_id=event_id,
                origin_time_utc=origin,
                label=event_id,
                latitude=-1.1,
                longitude=130.4,
                layers=None if i < 41 else {},
                counts=dict(stations=3, ncei_reported=2, ntwc_reported=1),
            )
        )
        key = "01-03-09-Irian_Jaya" if i == 0 else "01-03-19"
        page_url = f"{url}?p={key}"
        entry: dict[str, object] = dict(event_id=event_id, role="development", origin_utc=origin)
        entries.append(entry)
        if i >= 41:
            continue  # Controls need no source-page reads.
        path = f"data/raw/ntwc/batch-2026-10-30/{event_id}.html"
        html = (
            (
                '<a href="/previous.events/01-03-09-Irian_Jaya/tt.jpg">'
                '<img alt="Travel time map" src="small.jpg"></a>'
            )
            if i == 0
            else ""
        )
        source_id = f"ntwc-{event_id}"
        digest = source(path, html, source_id, page_url)
        entry.update(
            archive_path=path,
            archive_sha256=digest,
            archive_url=page_url,
            archive_key=key,
            selection_metadata=dict(
                event_id=event_id,
                archive_key=key,
                archive_url=page_url,
                url=page_url,
                archive_source_id=source_id,
                source_id=source_id,
                source_sha256=digest,
                local_path=path,
                component_event_ids=f"{event_id};usp000gs3t" if i == 0 else "",
                attribution_status="compound_unresolved" if i == 0 else "single_source_metadata",
            ),
        )
    events_path = tmp_path / "events.json"
    events_path.write_text(json.dumps({"events": events}), encoding="utf-8")
    catalog = tmp_path / "data/processed/multi-event/foundation-v2/catalog.json"
    catalog.parent.mkdir(parents=True)
    catalog.write_text(json.dumps({"entries": entries}), encoding="utf-8")
    manifest_path = tmp_path / "manifest.csv"
    with manifest_path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(manifest[0]))
        writer.writeheader()
        writer.writerows(manifest)
    return tmp_path, events_path, manifest_path, tmp_path / "report.csv"


def test_audit_stays_at_page_scope_for_a_sequence(inputs: tuple[Path, Path, Path, Path]) -> None:
    audit_contour_coverage(*inputs)
    output = inputs[-1]
    with output.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert [row["event_id"] for row in rows] == [
        "usp000gs2d",
        *(f"event-{i}" for i in range(1, 41)),
    ]
    row = rows[0]
    assert (
        row["static_map_url"]
        == "https://www.tsunami.gov/previous.events/01-03-09-Irian_Jaya/tt.jpg"
    )
    assert row["static_map_link_status"] == "archived_page_link_sequence_ambiguous"
    assert row["component_event_ids"] == "usp000gs2d;usp000gs3t"
    assert row["ncei_date_screen_status"] == "date_candidate_only"
    assert json.loads(row["ncei_candidate_layers"]) == [{"id": 19, "name": "2009/01/4 Within"}]
    assert (row["station_count"], row["ntwc_reported"], row["ncei_reported"]) == ("3", "1", "2")
    assert rows[1]["static_map_link_status"] == "no_labelled_link_in_screen"
    original = output.read_bytes()
    audit_contour_coverage(*inputs)
    assert output.read_bytes() == original


@pytest.mark.parametrize(
    "relative_path",
    [
        "data/raw/ntwc/batch-2026-10-30/usp000gs2d.html",
        "data/raw/ncei/ttt-contours-layer-inventory.json",
    ],
)
def test_corrupt_source_prevents_output(
    inputs: tuple[Path, Path, Path, Path],
    relative_path: str,
) -> None:
    (inputs[0] / relative_path).write_text("unexpected bytes", encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256"):
        audit_contour_coverage(*inputs)
    assert not inputs[-1].exists()


@pytest.mark.parametrize("identity_error", ["duplicate", "wrong_origin", "sealed"])
def test_requires_unique_development_identity(
    inputs: tuple[Path, Path, Path, Path],
    identity_error: str,
) -> None:
    catalog = inputs[0] / "data/processed/multi-event/foundation-v2/catalog.json"
    data = json.loads(catalog.read_text(encoding="utf-8"))
    target = data["entries"][-1]
    if identity_error == "duplicate":
        data["entries"].append(target.copy())
    elif identity_error == "wrong_origin":
        target["origin_utc"] = "2009-01-03T19:43:48.000Z"
    else:
        target["role"] = "sealed"
    catalog.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="development identity"):
        audit_contour_coverage(*inputs)
    assert not inputs[-1].exists()
