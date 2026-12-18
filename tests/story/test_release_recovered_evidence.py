import json
from pathlib import Path

import pytest

from scripts.story.release_recovered_evidence import RELEASE, coverage, release


def test_screen_distinguishes_unsearched_from_no_numeric_and_deduplicates() -> None:
    counts = coverage()
    assert len(counts) == 41
    assert counts["usp0008mdk"] == {"offshore": [0, 0], "coastal": [0, 0], "legacy": [0, 0]}
    assert counts["usp0007jcu"]["legacy"] == [7, 7]
    for source, total in [("offshore", [840, 1132]), ("coastal", [131, 144]), ("legacy", [23, 24])]:
        assert [sum(row[source][i] for row in counts.values()) for i in range(2)] == total


def test_frozen_release_reproduces_without_network() -> None:
    assert json.loads(RELEASE.read_text()) == release()


def test_reject_altered_validation(tmp_path: Path) -> None:
    changed = tmp_path / "events.csv"
    changed.write_text("event_id,minute\nusp0008mdk,9\n")
    with pytest.raises(ValueError, match="hash"):
        release(changed)
