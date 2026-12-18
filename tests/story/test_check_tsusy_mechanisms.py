from pathlib import Path

import pytest

from scripts.story.check_tsusy_mechanisms import audit, compare_product


def test_exact_tensor_and_nodal_plane_must_match_in_the_same_product() -> None:
    ih: dict[str, str] = dict.fromkeys(
        ("mrr", "mtt", "mpp", "mrt", "mrp", "mtp"), "100000000000000000000"
    )
    ih.update(strike="10", dip="25", rake="-40")
    tensor = {f"tensor-{k}": v for k, v in ih.items() if k.startswith("m")}
    plane1 = {f"nodal-plane-1-{k}": ih[k] for k in ("strike", "dip", "rake")}
    plane2 = {f"nodal-plane-2-{k}": ih[k] for k in ("strike", "dip", "rake")}
    assert compare_product("moment-tensor", ih, tensor | plane2)["exact_tensor_and_planes"] == "2"
    a = compare_product("moment-tensor", ih, tensor)
    b = compare_product(
        "moment-tensor", ih, tensor | plane1 | {"tensor-mrr": "100000000000000000001"}
    )
    assert a["tensor_exact"] == "true" and a["exact_tensor_and_planes"] == ""
    assert b["plane1_exact"] == "true" and b["exact_tensor_and_planes"] == ""
    wrapped = tensor | plane2 | {"nodal-plane-2-strike": "-350", "nodal-plane-2-rake": "320"}
    assert compare_product("moment-tensor", ih, wrapped)["exact_tensor_and_planes"] == ""
    assert compare_product("moment-tensor", ih, wrapped)["exact_tensor_and_planes_mod360"] == "2"
    wrapped["nodal-plane-2-dip"] = "385"
    assert compare_product("moment-tensor", ih, wrapped)["exact_tensor_and_planes_mod360"] == ""


def test_finite_fault_model_differences_wrap_strike_and_rake_but_not_dip() -> None:
    ih = {"strike": "359", "dip": "20", "rake": "-179"}
    usgs = {"model-strike": "1.0", "model-dip": "50", "model-rake": "179", "segments": "2"}
    result = compare_product("finite-fault", ih, usgs)
    assert result["model_strike"] == "1.0"
    assert result["model_strike_abs_diff_deg"] == "2.0"
    assert result["model_dip_abs_diff_deg"] == "30"
    assert result["model_rake_abs_diff_deg"] == "2"
    assert result["segments"] == "2"
    assert compare_product("finite-fault", ih, {})["model_strike_abs_diff_deg"] == ""


def test_missing_archived_receipt_cannot_emit_a_partial_csv(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    output = tmp_path / "mechanisms.csv"
    with pytest.raises(FileNotFoundError, match=r"usp0007jcu\.geojson\.sha256"):
        audit(root, tmp_path, tmp_path, output)
    assert not output.exists()
