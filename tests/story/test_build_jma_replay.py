"""Contract checks for the frozen, internal-only JMA replay."""

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from scripts.story import build_jma_replay as replay

ROOT = Path(__file__).resolve().parents[2]
TOKACHI = "official20030925195006360_27"


@pytest.fixture
def built() -> dict[str, Any]:
    if not all((ROOT / path).is_file() for path in replay.PINS):
        pytest.skip("local pinned JMA archive and validation inputs unavailable")
    return replay.build_replay(ROOT)


def test_released_replay_keeps_the_reviewed_cohort_and_bins(built: dict[str, Any]) -> None:
    assert built["schema_version"] == 1
    assert built["scope"] == "internal_directory_replay_only"
    assert built["public_release_allowed"] is False
    assert built["arrival_comparison_allowed"] is False
    assert built["physical_arrival_records_released"] == 0
    counts = json.loads((ROOT / replay.REVIEW).read_bytes())["events"]
    events = built["events"]
    assert len(events) == 16
    assert sum(len(event["reports"]) for event in events.values()) == 201
    assert set(events) == {eid for eid, event in counts.items() if event["jma"]["minute"]}
    for event_id, event in events.items():
        assert set(event) == {"originUtc", "reports"}
        assert event["originUtc"] == counts[event_id]["jma"]["originUtc"]
        bins = [0] * 30
        for report in event["reports"]:
            assert set(report) == {"line", "code", "name", "owner", "latMin", "lonMin", "seconds"}
            assert type(report["latMin"]) is type(report["lonMin"]) is int
            bins[int(report["seconds"] // 3600)] += 1
        assert bins == counts[event_id]["jma"]["bins"]


def test_tokachi_directory_appendix_keeps_nominal_integer_minutes(built: dict[str, Any]) -> None:
    tokachi = built["events"][TOKACHI]
    assert tokachi["originUtc"] == "2003-09-25T19:50:07.420000+00:00"
    by_code = {r["code"]: r for r in tokachi["reports"]}
    assert {k: by_code["10034"][k] for k in ("latMin", "lonMin", "name", "owner")} == {
        "latMin": 2583,
        "lonMin": 8691,
        "name": "AKKESHI",
        "owner": "Ports and Harbours Bureau",
    }
    assert (by_code["10239"]["latMin"], by_code["10239"]["lonMin"]) == (2507, 8467)
    assert (by_code["10223"]["latMin"], by_code["10223"]["lonMin"]) == (2527, 8436)
    assert not any(
        r["code"] in {"10034", "10239"}
        for event_id, event in built["events"].items()
        if event_id != TOKACHI
        for r in event["reports"]
    )


def test_release_bytes_and_precise_hour_boundaries(built: dict[str, Any]) -> None:
    payload = (json.dumps(built, indent=2, sort_keys=True) + "\n").encode("utf-8")
    assert (ROOT / replay.RELEASE).read_bytes() == payload
    by_line = {
        r["line"]: r["seconds"] for event in built["events"].values() for r in event["reports"]
    }
    assert by_line[189] == 79185.9 < 22 * 3600
    assert by_line[1715] == 7162.77 < 2 * 3600
    assert len(by_line) == 201


@pytest.fixture
def source_root(tmp_path: Path) -> Path:
    if not all((ROOT / path).is_file() for path in replay.PINS):
        pytest.skip("local pinned JMA archive and validation inputs unavailable")
    for path in replay.PINS:
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / path, target)
    return tmp_path


@pytest.mark.parametrize("path", replay.PINS)
def test_refuses_any_unpinned_input(source_root: Path, path: Path) -> None:
    with (source_root / path).open("ab") as stream:
        stream.write(b"\n")
    with pytest.raises(ValueError, match="SHA-256 disagreement"):
        replay.build_replay(source_root)


@pytest.mark.parametrize(
    ("path", "old", "new", "error"),
    [
        (replay.CLOCKS, b",65,31101,", b",065,31101,", "JMA report line 65"),
        (replay.CLOCKS, b",14801.37,", b",14802.37,", "elapsed_seconds"),
        (replay.CLOCKS, b"usp0008mdk,65,", b"sealed_event,65,", "event_id"),
        (replay.DIRECTORY, b"10034 AKKESHI", b"10039 AKKESHI", "Missing time or station"),
    ],
)
def test_rejects_inconsistent_evidence_even_after_hash_verification(
    source_root: Path,
    path: Path,
    old: bytes,
    new: bytes,
    error: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = source_root / path
    original = target.read_bytes()
    assert old in original
    changed = original.replace(old, new, 1)
    target.write_bytes(changed)
    monkeypatch.setitem(replay.PINS, path, hashlib.sha256(changed).hexdigest())
    with pytest.raises(ValueError, match=error):
        replay.build_replay(source_root)
