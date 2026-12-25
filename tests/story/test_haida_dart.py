"""Check scientific holds and timing contracts without station-year files."""

import csv
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from scripts.story import haida_dart as hd

ORIGIN = datetime.fromisoformat("2012-10-28T03:04:08.820Z")


def test_native_phase_and_fractional_utc_are_not_shifted() -> None:
    before = hd.slots(ORIGIN - hd.PRE, ORIGIN, 60)
    after = hd.slots(ORIGIN, ORIGIN + hd.POST, 60)
    assert (len(before), len(after)) == (60, 90)
    assert (before[-1] - ORIGIN).total_seconds() == -8.82
    assert (after[0] - ORIGIN).total_seconds() == 51.18
    assert after[-1].isoformat() == "2012-10-28T04:34:00+00:00"
    with pytest.raises(ValueError, match="UTC"):
        hd.slots(ORIGIN.replace(tzinfo=None), ORIGIN, 60)


def test_modes_keep_collisions_sentinels_and_missing_edges_separate() -> None:
    t = datetime(2012, 10, 28, 3, 5, tzinfo=UTC)
    data: list[hd.Telemetry] = [
        (t, "1", "9999.000", False),
        (t, "2", "2000.000", True),
        (t, "3", "2000.003", True),
        (t + timedelta(minutes=2), "2", "1999.999", True),
    ]
    metrics = hd.summarize(data, "46404", "2", t, t + timedelta(minutes=3))
    assert metrics["absent_slots"] == metrics["internal_gaps"] == 1
    assert metrics["max_internal_step_s"] == 120
    assert hd.overlap(data)["1_vs_2"]["numeric_pairs"] == 0
    assert hd.overlap(data)["2_vs_3"]["max_abs_difference_m"] == "0.003"
    with pytest.raises(ValueError, match="duplicate"):
        hd.overlap([*data, data[1]])


def test_deployment_dates_and_longitude_reject_ambiguity() -> None:
    def record(group: str, latitude: float, longitude: float) -> hd.Data:
        return dict(
            id=f"{group}_20121007to20150308",
            group=group,
            parentGroup=group,
            className="report_15sec",
            start="2012-10-07",
            end="2015-03-08",
            latitude=latitude,
            longitude=longitude,
        )

    samples = [record("46404", 45.8525, -128.78), record("46419", 48.76861, -129.62683)]
    domain = [217.0, 237.0, 45.0, 61.0]
    assert hd.deployments(samples, ORIGIN, domain).keys() == set(hd.STATIONS)
    with pytest.raises(ValueError, match="Ambiguous"):
        hd.deployments([*samples, samples[0]], ORIGIN, domain)
    with pytest.raises(ValueError, match="deployment"):
        hd.deployments(samples, datetime(2012, 10, 7, 3, tzinfo=UTC), domain)
    with pytest.raises(ValueError, match="deployment"):
        hd.deployments(samples, ORIGIN, [217.0, 237.0, 46.0, 61.0])


def test_telemetry_receipt_remains_separate_from_source_independence() -> None:
    receipt = json.loads((hd.OUT / "audit.json").read_bytes())
    with (hd.OUT / "windows.csv").open(encoding="utf-8", newline="") as file:
        table = list(csv.DictReader(file))
    assert len(table) == 12
    assert hd.digest(hd.OUT / "windows.csv") == receipt["windows_sha256"]
    assert set(receipt["stations"]) == set(hd.STATIONS)
    assert receipt["stations"]["46419"]["source_role"] == "source_fit_excluded"
    assert receipt["stations"]["46404"]["source_role"] == "candidate_unconfirmed"
    for station, item in receipt["stations"].items():
        assert item["eligible"] is False
        assert item["origin_bracket_s"] == [-8.82, 51.18]
        assert item["first_24min_unique_minutes"] == 24
        periods = [r for r in table if r["station"] == station and r["mode"] == "2"]
        assert [int(r["unique_numeric"]) for r in periods] == [60, 90]
        assert all(
            r["duplicate_excess"] == r["off_phase"] == r["absent_slots"] == "0" for r in periods
        )


def test_existing_directory_refused_before_reading_data(tmp_path: Path) -> None:
    path = tmp_path.resolve() / "windows.csv"
    path.write_bytes(b"prior")
    with pytest.raises(ValueError, match="fresh"):
        hd.build(path.parent)
    assert path.read_bytes() == b"prior"
