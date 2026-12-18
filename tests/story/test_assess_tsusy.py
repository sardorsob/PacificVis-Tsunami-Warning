"""Boundary tests for the versioned review, independent of private caches."""

from collections import Counter
from pathlib import Path

import pytest

from scripts.story.assess_tsusy import REVIEW, assess


def test_pinned_review_includes_every_hold_and_keeps_unknowns() -> None:
    rows = assess(REVIEW)
    assert len({r["event_id"] for r in rows}) == len(rows) == 33
    assert {r["atlas_admission"] for r in rows} == {"hold"}
    assert Counter(r["seed_status"] for r in rows) == {
        "paired": 24,
        "compound_hold": 4,
        "slump_hold": 1,
        "dry_or_missing_6_10": 3,
        "dry_or_missing_10": 1,
    }
    assert all((r["paired_n"] == "unknown") == (r["seed_status"] != "paired") for r in rows)
    assert sum(int(r["paired_n"]) for r in rows if r["seed_status"] == "paired") == 456548
    assert sum(int(r["isolated_zero_pixels_land_partial"]) for r in rows) == 2


@pytest.mark.parametrize("name", ["sources", "timing", "encoding", "pixels"])
def test_rejects_changed_review_before_writing(tmp_path: Path, name: str) -> None:
    for item in ("sources", "timing", "encoding", "pixels"):
        source = REVIEW / f"{item}.csv"
        content = source.read_bytes()
        (tmp_path / source.name).write_bytes(content[1:] if item == name else content)
    with pytest.raises(ValueError, match="changed input"):
        assess(tmp_path)
