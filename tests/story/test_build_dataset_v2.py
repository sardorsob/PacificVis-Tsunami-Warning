"""Checks that run with synthetic inputs and a full replay when the private cache is present."""

import csv
import json
from hashlib import sha256
from pathlib import Path

import pytest

from pipeline import atlas_dataset
from scripts.story import build_dataset_v2 as builder
from scripts.story import modern_reports


def test_refuses_public_or_existing_outputs(tmp_path: Path) -> None:
    with pytest.raises(FileExistsError):
        builder.build(tmp_path.resolve())
    for folder in ("app", "public", "site", "data/raw", "data/processed/story-dataset-v1"):
        with pytest.raises(ValueError, match="destination"):
            builder.build(builder.ROOT / folder / "example")
    redirect = tmp_path.resolve() / "redirect"
    redirect.symlink_to(tmp_path.resolve(), target_is_directory=True)
    with pytest.raises(ValueError, match="redirected"):
        builder.build(redirect / "example")


def test_reject_changed_or_redirected_receipt(tmp_path: Path) -> None:
    path = tmp_path.resolve() / "page"
    path.write_text("unreviewed")
    with pytest.raises(ValueError, match="Changed input"):
        builder._read(path, "0" * 64, [])  # pyright: ignore[reportPrivateUsage]
    alias = path.with_name("alias")
    alias.symlink_to(path)
    with pytest.raises(ValueError, match="redirected"):
        builder._read(alias, "0" * 64, [])  # pyright: ignore[reportPrivateUsage]


def test_bad_pages_are_rejected_before_loading_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path.resolve()
    monkeypatch.setattr(builder, "ROOT", folder)
    monkeypatch.setattr(modern_reports, "DIRECTORY", folder)
    data = json.dumps(dict(page=2, totalPages=1, totalItems=1, items=[])).encode()
    (folder / "23-1.json").write_bytes(data)
    receipt = dict(source="23", count=1, pages={"23-1.json": sha256(data).hexdigest()})
    with pytest.raises(ValueError, match="Incomplete"):
        builder._reports({"noaa": 23, "reports": 1}, receipt, [], set())  # pyright: ignore[reportPrivateUsage]


def test_offline_rebuild_and_legacy_parity(tmp_path: Path) -> None:
    if (
        not (atlas_dataset.V1_DATASET_DIR / "manifest.json").is_file()
        or not modern_reports.DIRECTORY.exists()
    ):
        pytest.skip("requires the approved local snapshots")
    package = builder.build(tmp_path.resolve() / "verification")
    manifest = json.loads((package / "manifest.json").read_bytes())
    assert sha256((package / "manifest.json").read_bytes()).hexdigest() == (
        atlas_dataset.V2_MANIFEST_SHA256
    )
    assert manifest["counts"] == builder.TOTALS
    assert len(manifest["inputs"]) == 152
    assert manifest["base"]["manifest_sha256"] == atlas_dataset.V1_MANIFEST_SHA256
    assert not manifest["restrictions"]["public_release_allowed"]
    for item in manifest["outputs"]:
        data = (package / item["path"]).read_bytes()
        assert sha256(data).hexdigest() == item["sha256"] and len(data) == item["bytes"]
    for name in builder.FIELDS:
        with (
            (atlas_dataset.V1_DATASET_DIR / f"{name}.csv").open() as a,
            (package / f"{name}.csv").open() as b,
        ):
            original = list(csv.reader(a))
            combined = list(csv.reader(b))
            assert [row[: len(original[0])] for row in combined[: len(original)]] == original
    coverage = json.loads((package / "coverage.json").read_bytes())
    assert coverage[:261] == json.loads(
        (atlas_dataset.V1_DATASET_DIR / "coverage.json").read_bytes()
    )
    assert sum(row["samples"] for row in coverage[261:]) == 591913
    assert sum(row["repeated"] for row in coverage[261:]) == 360
    assert sum(row["flagged_9999"] for row in coverage[261:]) == 3949
    assert all(
        row["time_basis"] == "unknown" and not row["playback_allowed"] for row in coverage[261:]
    )
