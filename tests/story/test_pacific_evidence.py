"""The research ledger must not imply detections, identity, or release eligibility."""

from scripts.story.pacific_evidence import reconcile


def test_fixed_cohort_and_no_double_counting() -> None:
    rows = reconcile()
    assert len(rows) == len({r["event_id"] for r in rows}) == 41
    assert sum(r["direct_numeric"] for r in rows) == 67
    assert sum(r["registry_only_numeric"] for r in rows) == 64
    assert sum(r["reference_only_numeric"] for r in rows) == 33
    assert sum(r["dart_numeric_station_years"] for r in rows) == 63
    assert sum(r["supported_post_blocks_with_baseline"] for r in rows) == 29
    assert sum(r["timed_ntwc_reports"] for r in rows) == 261
    assert sum(r["descriptive_pairs"] for r in rows) == 13
    assert all(r["onset_validation"] == "blocked_no_independent_picks" for r in rows)
