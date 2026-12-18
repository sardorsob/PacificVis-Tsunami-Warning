"""Keep the investigation denominator, identities and evidence types separate."""

from scripts.story.reconcile_pacific_evidence import compact_dms, reconcile


def test_coordinate_alternative_rejects_impossible_minutes() -> None:
    assert compact_dms("-124.388") == -(124 + 38 / 60 + 8 / 3600)
    assert compact_dms("-124.617") is None


def test_ledger_counts_windows_not_deployments_or_reports() -> None:
    events = reconcile()
    assert len(events) == len({x["event_id"] for x in events}) == 41
    assert sum(int(str(x["strict_numeric"])) for x in events) == 703
    assert sum(int(str(x["additional_numeric"])) for x in events) == 137
    assert [x["event_id"] for x in events if not x["series_found"]] == ["usp0008mdk"]
    assert all(x["onset_validation"] == "blocked_no_independent_picks" for x in events)
    assert sum(int(str(x["jma_minute"])) for x in events) == 201
