"""Reject incomplete and substituted bytes before producing a local manifest."""

from hashlib import sha256
from pathlib import Path

import numpy as np
import pytest

from scripts.story import collect_grid_scenarios
from scripts.story.collect_grid_scenarios import check_file, collect, matched_means


def test_like_for_like_means_use_one_finite_subset_and_area_weights() -> None:
    values = {
        "etopo": np.array([0.0, 120, 0, 0]),
        "scale": np.array([60.0, 0, 60, np.inf]),
        "source": np.array([30.0, 120, 60, 60]),
        "gebco": np.array([120.0, 120, np.inf, 60]),
    }
    result = matched_means(values, np.array([3.0, 1, 10, 1]))
    assert result == {
        "common_count": 2,
        "common_area_km2": 4.0,
        "product_min": 1.5,
        "scale_min": 1.25,
        "source_min": 0.375,
    }


def test_receipt_binds_regular_file_name_size_and_digest(tmp_path: Path) -> None:
    payload = b"verified"
    file = tmp_path / "a.bin"
    file.write_bytes(payload)
    receipt = {"file": file.name, "sha256": sha256(payload).hexdigest()}
    check_file(file, receipt, len(payload))
    for changed in ({"file": "../a.bin"}, {"sha256": "0" * 64}):
        with pytest.raises(ValueError):
            check_file(file, receipt | changed, len(payload))
    with pytest.raises(ValueError):
        check_file(file, receipt, 4)
    alias = tmp_path / "alias.bin"
    alias.symlink_to(file)
    with pytest.raises(ValueError):
        check_file(alias, receipt | {"file": alias.name}, len(payload))


def test_incomplete_run_never_publishes_partial_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(collect_grid_scenarios, "LOCAL_ROOT", tmp_path)
    with pytest.raises((ValueError, FileNotFoundError)):
        collect(tmp_path)
    assert not (tmp_path / "summary").exists()
