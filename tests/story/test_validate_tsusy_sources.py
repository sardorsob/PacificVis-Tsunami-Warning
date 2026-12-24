import csv
import json
from hashlib import sha256
from pathlib import Path

import numpy as np
import pytest

from scripts.story import validate_tsusy_sources
from scripts.story.validate_tsusy_sources import audit, grid_diagnostics


def test_native_diagnostics_preserve_nonfinite_classes_and_wrap_only_longitude() -> None:
    # Native arrays are longitude first. The zero at x=0 has a finite seam neighbor;
    # the zero at y=0 does not see the finite cell on the opposite latitude edge.
    values = np.full((6, 4), np.nan)
    values[0, 2] = values[3, 0] = 0
    values[5, 2] = 7
    values[3, 3] = 1
    values[1, 0] = -np.inf
    values[2, 0] = np.inf
    values[4, 3] = -1
    row = grid_diagnostics(values, np.arange(0, 360, 60), np.array([-90, -30, 30, 90]), 0, 30)
    assert row["zero_count"] == 2
    assert row["isolated_zero_count"] == 1
    assert row["nan_count"] == 17
    assert row["neginf_count"] == row["posinf_count"] == row["negative_count"] == 1
    assert row["nearest_cell_state"] == "zero"
    assert row["nearest_zero_km"] == 0
    assert row["farthest_zero_row"] == 0
    assert row["farthest_zero_col"] == 3
    assert row["farthest_zero_lon"] == 180
    assert row["farthest_zero_lat"] == -90
    assert row["farthest_zero_km"] == pytest.approx(13343.39, abs=0.01)
    assert row["remote_positive_min_raw"] == 1


def test_event_index_is_rejected_before_any_unpinned_source_read(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    manifest = tmp_path / "artifacts/eda/story/animation-recovery-v1/native-grids.csv"
    manifest.parent.mkdir(parents=True)
    manifest.write_bytes((root / manifest.relative_to(tmp_path)).read_bytes())
    events = tmp_path / "app/demo-public/data/events.json"
    events.parent.mkdir(parents=True)
    events.write_text('{"events": []}', encoding="utf-8")
    output = tmp_path / "sources.csv"
    with pytest.raises(ValueError, match="Receipt mismatch: app/demo-public/data/events.json"):
        audit(tmp_path, tmp_path / "nonexistent-raw", output)
    assert not output.exists()


def test_changed_catalog_does_not_emit_a_partial_audit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ids = [f"synthetic-{i:02}" for i in range(33)]
    events = tmp_path / validate_tsusy_sources.EVENTS
    events.parent.mkdir(parents=True)
    events.write_text(
        json.dumps(
            {
                "events": [
                    dict(
                        event_id=eid,
                        origin_time_utc="1996-06-10T12:00:00Z",
                        longitude=0.0,
                        latitude=0.0,
                        magnitude=7.0,
                    )
                    for eid in ids
                ]
            }
        ),
        encoding="utf-8",
    )
    catalog = b'[{"synthetic": 1}]'
    receipt = dict(
        status="native_research_only",
        event_id="",
        catalog_file="1996-06-10.json",
        catalog_sha256=sha256(catalog).hexdigest(),
        catalog_size=len(catalog),
        catalog_url=f"{validate_tsusy_sources.CATALOG}date-ini=1996-06-10&date-end=1996-06-11",
        grid_file="",
        display_allowed="false",
    )
    manifest = tmp_path / validate_tsusy_sources.MANIFEST
    manifest.parent.mkdir(parents=True)
    with manifest.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(receipt))
        writer.writeheader()
        writer.writerows(receipt | dict(event_id=eid, grid_file=f"{eid}.nc") for eid in ids)
    monkeypatch.setattr(
        validate_tsusy_sources, "EVENTS_SHA", sha256(events.read_bytes()).hexdigest()
    )
    monkeypatch.setattr(
        validate_tsusy_sources, "MANIFEST_SHA", sha256(manifest.read_bytes()).hexdigest()
    )
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "1996-06-10.json").write_bytes(b'[{"synthetic": 2}]')
    output = tmp_path / "sources.csv"
    with pytest.raises(ValueError, match="Receipt mismatch: 1996-06-10.json"):
        audit(tmp_path, raw, output)
    assert not output.exists()
