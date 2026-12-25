"""Verify the held-source inventory without requiring local raw files."""

import json

import pytest

from scripts.story.fine_relief import FINE_PIN, MANIFEST, decode_tile
from scripts.story.recovery_support import STORY, TRIALS
from scripts.story.retain_travel import digest


def test_relief_identity_and_precision() -> None:
    assert digest(MANIFEST) == FINE_PIN
    assert len(json.loads(MANIFEST.read_text())["sha256"]) == 18
    with pytest.raises(ValueError, match="signed"):
        decode_tile(b"ihdr" + bytes(11))
    with pytest.raises(ValueError, match="signed"):
        decode_tile(b"ihdr" + bytes(10) + b"\x8f\xff\x51" + bytes(40))


def test_point_trials_preserve_registration_and_clocks() -> None:
    data = json.loads((STORY / "recovery-support-v1/support.json").read_text())
    sources = data["sources"]
    assert len(sources["etopo2"]) == 16
    for a, b in (("etopo2", "gebco2"), ("etopo6", "gebco6")):
        assert sources[a].keys() == sources[b].keys()
        for key, entry in sources[a].items():
            assert entry["cell"] == sources[b][key]["cell"]
    experiments = data["experiments"]
    assert set(experiments) == set(TRIALS)
    assert len({e["origin_utc"] for e in experiments.values()}) == 5
    assert [len(experiments[e]["contrasts"]) for e in TRIALS] == [1, 1, 4, 4, 2]
    for eid, e in experiments.items():
        assert set(e["fields"]) == {g for g in sources if sources[g][eid]["pacific"]}
        for key, field in e["fields"].items():
            assert sources[key][eid]["state"] == "wet"
            assert field["source_time_s"] == 0
        for pair, result in e["contrasts"].items():
            assert set(pair.split("_minus_")) <= e["fields"].keys()
            assert 0 < result["both_finite_count"] <= result["total_count"] == 64800
    assert sorted(r["all_four"] for r in data["offshore_connected"].values()) == [
        161,
        186,
        215,
        241,
    ]
