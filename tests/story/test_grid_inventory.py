"""Baseline contracts using portable receipts only, independent of local research mounts."""

import csv
import json
from collections import Counter
from pathlib import Path

import pytest

from scripts.story import grid_inventory as inv


def load_rows(name: str) -> list[inv.Entry]:
    with (inv.SUMMARY / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_disjoint_playback_and_comparison_denominators() -> None:
    manifest = json.loads((inv.SUMMARY / "inventory.json").read_bytes())
    for name, pin in manifest["tables_sha256"].items():
        assert inv.digest(inv.SUMMARY / name) == pin
    events = load_rows("events.csv")
    contrasts = load_rows("comparisons.csv")
    assert inv.counts(events, contrasts) == manifest["counts"]
    assert len(events) == len({e["event_id"] for e in events}) == 49
    assert sorted(Counter(e["playback"] for e in events).values()) == [8, 8, 33]
    standard = [r for r in contrasts if r["scope"] == "standard"]
    assert len(standard) == 196
    assert {(r["event_id"], r["pair"]) for r in standard} == {
        (e["event_id"], mode) for e in events for mode in inv.STANDARD
    }
    excluded = [r for r in standard if r["status"] == "excluded"]
    assert len(excluded) == 42
    assert Counter(r["reason"] for r in excluded) == manifest["excluded_by_reason"]
    assert all(r["reason"] and not r["sha256"] for r in excluded)
    assert (
        manifest["upper_bound_before_attribution"]
        == 174
        < manifest["required_for_90_percent"]
        == 177
    )
    assert manifest["counts"]["interactive_events"] == 42
    assert manifest["counts"]["calculated_events"] == 46
    assert manifest["counts"]["standard_events"] == 40
    assert all(r["public"] == "withheld" for r in contrasts)


def test_held_components_use_individual_clocks_without_inflating_event_count() -> None:
    comparisons = load_rows("comparisons.csv")
    offline = [r for r in comparisons if r["scope"] == "offline"]
    assert len(offline) == 12
    assert len({row["event_id"] for row in offline}) == 4
    assert len({row["scenario_id"] for row in offline}) == 5
    anchors = {r["event_id"]: r["origin_utc"] for r in load_rows("events.csv")}
    displaced = [row for row in offline if row["scenario_id"] != row["event_id"]]
    assert len(displaced) == 4
    assert all(r["origin_utc"] != anchors[r["event_id"]] for r in displaced)
    assert all(r["origin_utc"] == anchors[r["event_id"]] for r in comparisons if r not in displaced)
    labeled = [row for row in load_rows("events.csv") if row["label"].startswith("Shing")]
    assert len(labeled) == 2
    assert len({r["event_id"] for r in labeled}) == len({r["origin_utc"] for r in labeled}) == 2
    assert {r["ih_grid_status"] for r in labeled} == {"unavailable"}


def test_local_payload_receipts_are_unique_and_independently_counted() -> None:
    receipts = load_rows("receipts.csv")
    assert len({r["path"] for r in receipts}) == len(receipts)
    hashes = {r["sha256"] for r in receipts if r["layer"] in {"standard_bin", "alternative_bin"}}
    assert len(hashes) == 167
    displayed = [row for row in load_rows("comparisons.csv") if row["status"] == "local"]
    assert hashes == {r["sha256"] for r in displayed}
    assert sum(r["scope"] == "standard" for r in displayed) == 154
    assert sum(r["scope"] == "component" for r in displayed) == 8
    assert sum(r["scope"] == "coastal_experiment" for r in displayed) == 5


def test_joins_reject_duplicate_ids_and_changed_clocks() -> None:
    with pytest.raises(ValueError, match="Duplicate"):
        inv.unique([dict(id="one"), dict(id="one")], "id")
    event: inv.Data = dict(
        event_id="one", origin_time_utc="1998-01-01T00:00:00Z", latitude=2, longitude=1
    )
    with pytest.raises(ValueError, match="mismatch"):
        inv.identity(event, dict(origin_utc="1998-01-01T00:00:01Z", latitude=2, longitude=1))


def test_tampered_payloads_fail_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(inv, "ROOT", tmp_path.resolve())
    path = tmp_path.resolve() / "a.bin"
    path.write_bytes(b"wrong payload")
    with pytest.raises(ValueError, match="SHA-256"):
        inv.Audit().check(path, "0" * 64, "standard_bin")
    with pytest.raises(ValueError, match="truncated"):
        inv.Audit().check(path, inv.digest(path), "standard_bin", 1)
