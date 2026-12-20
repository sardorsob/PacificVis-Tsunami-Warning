"""Follow-up evidence must preserve source identity and keep arrival gates closed."""

import json
from pathlib import Path

import pytest

from analysis.story.followups import (
    FollowupInputs,
    load_followup_inputs,
    metadata_index,
    run_followups,
)

ROOT = Path(__file__).resolve().parents[2]
PROCESSED = ROOT / "data/processed/tohoku/2026-09-09-valparaiso-reviewed-7576ffb-a"
ATLAS = ROOT / "artifacts/logs/runs/2026-09-16__0351__story-atlas__6c35d78"
SHARED = ROOT / "artifacts/eda/shared/2026-10-05-final"
RELEASE = ROOT / "artifacts/releases/tohoku-descriptive-v1.json"
CONFIG = ROOT / "config/story-followups.toml"


def test_normalized_metadata_keeps_identity_zero_and_qc(inputs: FollowupInputs) -> None:
    row = inputs.metadata[("valp", "2011-03-12T01:30:00Z")]
    assert row["observation_id"] == "valp-2011-03-12T01:30:00Z"
    assert float(row["raw_value"]) == 0
    assert json.loads(row["source_extra"])["out_of_range"] == "T"
    assert len(inputs.atlas.stations) == 10
    assert len(inputs.shared["picks"]) == 160


def test_metadata_rejects_orphans_duplicates_and_semantics() -> None:
    station = dict(station_id="s", source_id="publisher", units="m", vertical_reference="unknown")
    row = dict(
        station_id="s",
        source_id="publisher",
        units="m",
        vertical_reference="unknown",
        observed_at_utc="2011-03-11T00:00:00Z",
        observation_id="sample",
        source_time="original",
        source_extra="",
        raw_value="0",
    )
    assert (
        metadata_index([row], {"s": station})[("s", row["observed_at_utc"])]["source_time"]
        == "original"
    )
    for rows in [[row, row], [row | {"station_id": "orphan"}], [row | {"units": "cm"}]]:
        with pytest.raises(ValueError):
            metadata_index(rows, {"s": station})


def test_changed_fingerprint_fails_before_loading_data(tmp_path: Path) -> None:
    (tmp_path / "inputs.json").write_text(
        json.dumps([{"path": "config/story-followups.toml", "sha256": "bad"}]), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="checksum"):
        load_followup_inputs(PROCESSED, tmp_path, SHARED, RELEASE, CONFIG)


def test_reviewed_atlas_replays_without_the_live_report(monkeypatch: pytest.MonkeyPatch) -> None:
    if not PROCESSED.exists():
        pytest.skip("accepted local scientific cache unavailable")
    live_report = ROOT / "context/story/EDA_REPORT.md"
    read_bytes = Path.read_bytes

    def no_live_report(path: Path) -> bytes:
        if path == live_report:
            raise FileNotFoundError(path)
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", no_live_report)
    result = load_followup_inputs(PROCESSED, ATLAS, SHARED, RELEASE, CONFIG)
    recorded = {entry["path"] for entry in result.fingerprints}
    assert live_report.relative_to(ROOT).as_posix() not in recorded
    assert {
        path.relative_to(ROOT).as_posix()
        for path in (
            ATLAS / "meta.json",
            ATLAS / "metrics.json",
            ATLAS / "outputs.json",
            ROOT / "config/story-atlas-decisions.toml",
        )
    } <= recorded


@pytest.mark.parametrize(
    ("target", "changed", "error", "message"),
    [
        (ATLAS / "inputs.json", b" ", ValueError, "checksum mismatch: .*inputs.json"),
        (ATLAS / "outputs.json", None, FileNotFoundError, "outputs.json"),
        (ATLAS / "outputs.json", b" ", ValueError, "checksum mismatch: .*outputs.json"),
        (ATLAS / "meta.json", b"changed metadata", ValueError, "checksum mismatch: reconstructed"),
        (
            ROOT / "artifacts/eda/story" / ATLAS.name / "decision-ledger.csv",
            b"\n",
            ValueError,
            "checksum mismatch: .*decision-ledger.csv",
        ),
    ],
)
def test_reviewed_atlas_rejects_missing_or_changed_evidence(
    target: Path,
    changed: bytes | None,
    error: type[Exception],
    message: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if not PROCESSED.exists():
        pytest.skip("accepted local scientific cache unavailable")
    read_bytes = Path.read_bytes

    def alter_evidence(path: Path) -> bytes:
        if path != target:
            return read_bytes(path)
        if changed is None:
            raise FileNotFoundError(path)
        data = read_bytes(path)
        if target.name == "meta.json":
            meta = json.loads(data)
            meta["commands"][0] = changed.decode("utf-8")
            return json.dumps(meta).encode("utf-8")
        return data + changed

    monkeypatch.setattr(Path, "read_bytes", alter_evidence)
    with pytest.raises(error, match=message):
        load_followup_inputs(PROCESSED, ATLAS, SHARED, RELEASE, CONFIG)


def test_followup_rechecks_replayed_report_inputs(
    inputs: FollowupInputs, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    metrics_path = ATLAS / "metrics.json"
    read_bytes = Path.read_bytes

    def change_metrics_bytes(path: Path) -> bytes:
        data = read_bytes(path)
        return data + b" " if path == metrics_path else data

    monkeypatch.setattr(Path, "read_bytes", change_metrics_bytes)
    output = tmp_path / "followups"
    with pytest.raises(ValueError, match=r"checksum mismatch: .*metrics\.json"):
        run_followups(inputs, ("inputs",), output)
    assert not output.exists()
