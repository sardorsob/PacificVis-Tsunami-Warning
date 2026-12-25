"""Check withheld dispositions without requiring the private station archive."""

import csv
import json
from collections import Counter
from pathlib import Path

import pytest

from scripts.story import offshore_observations as audit


def test_probe_coordinates_use_wrapped_longitude_and_never_snap() -> None:
    probes = [(227.0, 52.5)]
    bounds = [217.0, 237.0, 45.0, 61.0]
    exact = audit.spatial((-133.0, 52.5), bounds, probes)
    assert exact["inside"] == exact["identical_probe"] == "true"
    coast = audit.spatial((-133.005139, 54.189986), bounds, probes)
    assert coast["inside"] == "true"
    assert coast["identical_probe"] == "false"
    assert float(coast["nearest_probe_km"]) > 180
    assert audit.spatial((-150.0, 53.0), bounds, probes)["inside"] == "false"


def test_duplicate_times_and_fractional_origin_preserve_actual_support() -> None:
    stamps = [
        (0.0, True),
        (60.0, True),
        (60.0, True),
        (120.0, False),
        (180.0, True),
        (1500.0, True),
    ]
    result = audit.timing(stamps, 60.5, 60)
    assert result["duplicate_rows"] == "1"
    assert result["numeric_unique"] == "3"
    assert result["pre_hour"] == "1"
    assert result["post_24min"] == "2"
    assert result["max_internal_gap_s"] == "1320"
    assert result["first_s"] == "-60.5"
    assert result["last_s"] == "1439.5"


def test_no_mixing_historical_utc_columns(tmp_path: Path) -> None:
    file = tmp_path / "foo_A_1970.001"
    file.write_text(
        "Test NONE NOS Continuous 9 -86 19700101\n"
        "Pressure m UTC 1 min Unknown NTWC Unfiltered\n"
        "instrument\nData Format: epoch and UTC\n0 0.01 19700101000001\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="UTC"):
        audit.archive(file, 0.0)


def test_known_source_fits_and_uncertain_members_never_score() -> None:
    assert audit.exclusion("atico", "1615680") == "source_fit"
    assert audit.exclusion("hojancha", "43413") == "source_fit"
    assert audit.exclusion("haida", "46419") == "source_fit"
    assert audit.exclusion("tocopilla", "32401") == "inversion_membership_unresolved"
    assert audit.exclusion("haida", "lpbc") == "independence_not_demonstrated"


def test_verified_windows_and_holds_reconcile() -> None:
    folder = audit.OUTPUT
    data = json.loads((folder / "audit.json").read_bytes())
    assert data["eligible"] == 0 and data["raw_files"] == 240
    for name, pin in data["outputs"].items():
        assert audit.digest(folder / name) == pin
    with (folder / "windows.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    with (folder / "events.csv").open(encoding="utf-8") as handle:
        cases = {row["case"]: row for row in csv.DictReader(handle)}
    assert len(rows) == len({row["sha256"] for row in rows}) == 240
    assert sum(row["inside"] == "true" and int(row["post_24min"]) > 0 for row in rows) == 38
    assert (
        Counter(row["disposition"] for row in rows)["headerless_identity_and_clock_unresolved"] == 7
    )
    assert {key: int(row["in_domain_with_numeric"]) for key, row in cases.items()} == {
        "atico": 0,
        "tocopilla": 2,
        "hojancha": 0,
        "haida": 36,
    }
    assert all(
        row["validation"] == "withheld" and row["last_sample_s"] == "1440" for row in cases.values()
    )
    (station,) = [r for r in rows if r["station"] == "32401"]
    assert float(station["report_offset_km"]) == pytest.approx(17.917)
    assert int(station["duplicate_rows"]) > 0
    assert int(station["post_24min"]) == 1
    assert float(station["nearest_probe_km"]) > 320
    assert cases["haida"]["changed_since_prior_qc"] == "5"
