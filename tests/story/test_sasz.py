"""Verify Atico scenario identity and keep unsupported coastal observations withheld."""

import csv
import json
from datetime import UTC, datetime, timedelta

import pytest

from scripts.story import atico_hawaii as hawaii
from scripts.story import sasz


def test_historical_sasz() -> None:
    sasz.check_pin(sasz.OUT / "source.json", sasz.PIN)
    rows = json.loads((sasz.OUT / "source.json").read_bytes())["rows"]
    assert list(rows) == ["sasza15", "sasza16", "saszb16"]
    assert [v[-1] for v in rows.values()] == [5.70, 1.98, 2.90]
    reference = json.loads((sasz.OUT / "sasz.json").read_bytes())
    for stem in ("sasz", "sasz-product", "sasz-time"):
        m = json.loads((sasz.OUT / (stem + ".json")).read_bytes())
        assert m["catalog"] == sasz.PIN
        assert m["dtopo_sha256"] == reference["dtopo_sha256"]
        assert "Kahului" in m["slip_scope"]
        assert [r["status"] for r in m["comparisons"].values()] == [
            "within pilot tolerances",
            "within pilot tolerances",
            "caution",
        ]
        assert m["comparisons"]["p3"]["first_crossings_s"] == [[None, None], [None, None]]
    if (sasz.ROOT / "data/raw/sasz-v1/gica.pdf").exists():
        units = sasz.historical_units()
        assert [v["depth"] for v in units.values()] == [20450, 21280, 5000]
        assert all(v["latitude"] < 0 for v in units.values())


def test_same_sites_distinct_scenarios() -> None:
    for name, peaks in (
        ("sasz-v1/sasz", [0.23531101, 0.26916451, 0.00397927]),
        ("atico-pilot-v1/etopo2", [0.20789693, 0.35597135, 0.04920335]),
    ):
        with (sasz.STORY / (name + ".csv")).open() as handle:
            rows = [r for r in csv.DictReader(handle) if r.get("arcmin", "2") == "2"]
        for (site, coords), peak in zip(sasz.SITES.items(), peaks, strict=True):
            samples = [r for r in rows if r["probe"] == site]
            assert {(float(r["lon_e"]), float(r["lat_n"])) for r in samples} == {tuple(coords)}
            assert [int(r["elapsed_s"]) for r in samples] == list(range(0, 1441, 60))
            assert max(abs(float(r["eta_m"])) for r in samples) == peak


def test_flagged_windows_withheld() -> None:
    start = datetime(2001, 6, 24, 10, tzinfo=UTC)
    levels = {
        (start + timedelta(minutes=i * 6)).strftime("%Y-%m-%d %H:%M"): dict(
            q="v", f="0,0,0,0", v="1"
        )
        for i in range(30)
    }
    tide = dict.fromkeys(levels, 1.0)
    assert hawaii.window(levels, tide, start)["centered_rms_mm"] == 0
    levels[next(iter(levels))]["f"] = "0,0,1,0"
    assert hawaii.window(levels, tide, start)["centered_rms_mm"] is None
    levels[next(iter(levels))]["q"] = "p"
    with pytest.raises(ValueError):
        hawaii.window(levels, tide, start)
    hawaii.check_pin(hawaii.OUT / "receipt.json", hawaii.RECEIPT)
    result = json.loads((hawaii.OUT / "audit.json").read_bytes())
    rows = result["hawaii"]
    candidates = result["regional_records"]
    assert len(candidates) == 38
    assert {
        r["station"] for r in candidates if r["etopo2"] == r["gebco2"] == "wet with 9/9 wet pixels"
    } == {"32401", "8812a"}
    assert [row["after"]["clean"] for row in rows.values()] == [9, 4]
    assert all(r["after"]["centered_rms_mm"] is None for r in rows.values())


def test_regional_telemetry() -> None:
    from scripts.story import regional_dart as dart

    records = json.loads((dart.OUT / "windows.json").read_bytes())
    assert len(records) == 16 and all(r["validation"] == "withheld" for r in records)
    complete = [
        r for r in records if r["mode2_post"]["window_valid_height_unique_timestamps"] == 120
    ]
    assert len(complete) == 13
    assert all(r["mode2_post"]["window_max_valid_height_gap_s"] == 60 for r in complete)
    assert (
        sum(r["mode2_pre"]["window_valid_height_unique_timestamps"] == 60 for r in complete) == 11
    )
    assert records[0]["file"] == "32401t2007.txt.gz"
    assert records[0]["first24"]["window_duplicate_timestamp_rows"] == 6
    if (dart.RAW / "index.html").is_file():
        assert dart.screen() == records
