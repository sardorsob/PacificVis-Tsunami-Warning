"""North-only extension contracts for the retained legacy controls."""

from hashlib import sha256
from pathlib import Path

import numpy as np
import pytest

from scripts.story import build_grid_north as north
from scripts.story.export_grid_pairs import RECORD, Sample
from scripts.story.retain_travel import cohort


def test_frozen_legacy_inputs_match_control_cohort() -> None:
    controls = cohort()
    assert set(north.LEGACY_PINS) == set(controls)
    for event_id, event in controls.items():
        prior = north.legacy_index(event_id, event)
        assert set(prior["pairs"]) == {"product", "scale"}
        assert prior["event"]["origin_utc"] == event["origin_utc"]
    event = controls[north.PILOT] | {"longitude": "0"}
    with pytest.raises(ValueError, match="event identity mismatch"):
        north.legacy_index(north.PILOT, event)


def test_build_refuses_existing_output_and_wrong_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "runs"
    root.mkdir()
    existing = root / "existing"
    existing.mkdir()
    monkeypatch.setattr(north, "LOCAL_ROOT", root)
    for invalid in (root, existing, tmp_path / "outside"):
        with pytest.raises(ValueError, match="new directory"):
            north.build(tmp_path, invalid)
    assert not (tmp_path / "outside").exists()


def test_north_pair_keeps_legacy_screen_without_gebco_horizon() -> None:
    depth = np.full(4, 100.0)
    open_state = np.zeros(4, dtype=np.uint8)
    a = Sample(np.array([108000.0, 108000.0, 108000.0, 108000.0]), depth, open_state)
    b = Sample(np.array([107999.01, 107999.01, 104399.99, 108000.01]), depth, open_state)
    gebco = Sample(np.array([109000.0, 111600.01, 108000.0, 108000.0]), depth, open_state)
    payload, counts = north.pair_bytes(a, b, gebco, np.zeros(4, dtype=bool))
    records = np.frombuffer(payload, dtype=RECORD)
    assert records["state"].tolist() == [0, 7, 7, 6]
    assert records["a_seconds"].tolist() == records["b_seconds"].tolist() == [108000, 0, 0, 0]
    assert records["flags"].tolist() == [20, 0, 0, 0]  # earlier by less than one minute
    assert records["a_depth_m"].tolist() == records["b_depth_m"].tolist() == [100, 0, 0, 0]
    assert counts["valid"] == 1 and sum(counts.values()) == 4


def test_legacy_pair_verification_rejects_changed_replay_and_stored_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(north, "LEGACY_ROOT", tmp_path)
    (tmp_path / "approved").mkdir()
    payload = b"pinned payload"
    counts = {"valid": 1}
    event_id = north.PILOT
    filename = f"{event_id}.product.bin"
    prior = dict(
        file=filename,
        byte_length=len(payload),
        sha256=sha256(payload).hexdigest(),
        state_counts=counts,
    )
    stored = tmp_path / "approved" / filename
    stored.write_bytes(payload)
    north.verify_legacy_pair(event_id, "product", payload, counts, prior)
    with pytest.raises(ValueError, match="replay mismatch"):
        north.verify_legacy_pair(event_id, "product", payload, {"valid": 0}, prior)
    stored.write_bytes(payload.upper())
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        north.verify_legacy_pair(event_id, "product", payload, counts, prior)
