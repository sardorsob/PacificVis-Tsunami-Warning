from hashlib import sha256
from pathlib import Path

import pytest

from scripts.story.audit_replay_coverage import Report, TimedPoints, count_marks, load_arrivals


def test_replay_counts_distinct_rendered_positions_and_times_by_source() -> None:
    def report(
        source: str, site: str | None, minutes: int, *,
        flags: list[str] | None = None, estimate: int | None = None,
    ) -> Report:
        return {
            "source": source, "site_id": site, "reported_minutes": minutes,
            "estimate_minutes": estimate, "source_flags": flags or [],
        }

    arrivals: TimedPoints = {
        "places": [{"site_id": site, "x": 10, "y": 20} for site in ["a", "b"]],
        "reports": [
            report("ntwc", "a", 0, estimate=8),
            report("ntwc", "b", 0),
            report("ntwc", "b", 15),
            report("ntwc", "b", 1800),
            report("ntwc", "b", -1),
            report("ntwc", None, 5),
            report("ncei", "a", 15),
            report("ncei", "b", 15, flags=["doubtful"]),
        ],
    }
    counts = count_marks(arrivals)
    assert counts["ntwc_reported"] == (3, 1, 2, 2)
    assert counts["ntwc_estimate"] == (1, 1, 1, 1)
    assert counts["ncei_unflagged"] == (1, 1, 1, 1)
    assert counts["ncei_doubtful"] == (1, 1, 1, 1)


def test_unknown_site_is_an_error_not_unplaced() -> None:
    with pytest.raises(ValueError, match="unlisted place"):
        count_marks({
            "places": [],
            "reports": [{
                "site_id": "not-exported", "source": "ntwc", "reported_minutes": 1,
                "estimate_minutes": None, "source_flags": [],
            }],
        })


def test_corrupted_served_asset_is_rejected_before_parse(tmp_path: Path) -> None:
    (tmp_path / "event.json").write_bytes(b"[]")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        load_arrivals(
            tmp_path, {"path": "event.json", "bytes": 2, "sha256": sha256(b"{}").hexdigest()},
            "event", "2012-01-01T00:00:00Z",
        )
