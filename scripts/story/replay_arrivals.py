"""Reproduce the reviewed arrivals in unserved staging, without reverting station traces."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
import tomllib
from pathlib import Path
from typing import Any

from analysis.story.arrivals_export import INPUTS, export_arrivals
from analysis.story.demo_export import (
    _path,  # pyright: ignore[reportPrivateUsage]
    _write_json,  # pyright: ignore[reportPrivateUsage]
)
from analysis.story.display_records import _read_member  # pyright: ignore[reportPrivateUsage]

INDEX_SHA256 = "1ec0d8ad3e4f570c87a6c681ae067ecc57ca16ca15e22cdd911df95a81985986"
# Original 54-file staging export, also reproduced with the retained pre-join manifests.
FULL_SHA256 = "507099c4a3ff43239c5f0ec5d854de0b0d2a8ab171dc3d5a147dd5c4ed6be9f7"
BUNDLES = "app/demo-public/data"


def verify_full_export(bundle: Path) -> None:
    """Include the five unserved candidates, which have no pin in events.json."""
    digest = hashlib.sha256()
    for path in sorted(bundle.iterdir()):
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"invalid full export member: {path.name}")
        digest.update(path.name.encode("utf-8") + b"\0")
        digest.update(path.read_bytes())
    if digest.hexdigest() != FULL_SHA256:
        raise ValueError("full export differs from the reviewed 54 candidates")


def _checked(path: Path, expected: str) -> bytes:
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"checksum mismatch: {path}")
    return data


def _original_records(
    manifest: dict[str, Any], viewer: Path, waveforms: list[dict[str, Any]]
) -> None:
    """Recover the original single-file metadata only in the isolated replay root."""
    assets = {item["path"]: item for item in manifest["assets"]}
    for station in manifest["stations"]:
        if "sources" not in station:
            continue
        source = station["source"]
        matches = [w for w in waveforms if w["source_id"] == source["source_id"]]
        if (
            len(matches) != 1
            or matches[0]["display_station_key"] != station["display_station_key"]
            or matches[0]["source_sha256"] != source["sha256"]
        ):
            raise ValueError("missing or ambiguous historical station input")
        data, rows = _read_member(
            viewer, matches[0], manifest["event"]["event_id"], manifest["window"]
        )
        del station["sources"]
        station["rows"] = len(rows)
        asset = assets[f"stations/{station['station_id']}.csv.gz"]
        asset.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    manifest["accounting"]["rows"] = sum(s["rows"] for s in manifest["stations"])


def replay_arrivals(root: Path, output: Path) -> Path:
    """Export all candidates; only retain the result if every listed file matches its pin."""
    root = root.resolve()
    output = output.resolve()
    if any(output.is_relative_to((root / name).resolve()) for name in ("app", "public")):
        raise ValueError("replay requires unserved staging")
    served = _path(root, BUNDLES)
    index = json.loads(_checked(_path(served, "events.json"), INDEX_SHA256))
    config = root / "config/story-arrivals.toml"
    destination = output / "story-arrivals-v2"
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    settings = tomllib.loads((root / "config/story-display-records.toml").read_text("utf-8"))
    catalog_path = _path(root, settings["catalog"])
    catalog = json.loads(_checked(catalog_path, settings["catalog_sha256"]))
    waves = {event["event_id"]: event["waveforms"] for event in catalog["events"]}
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        source = Path(tmp)
        for relative in INPUTS:
            target = source / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(_path(root, relative), target)
        for event in index["events"]:
            ref = event["arrivals"]
            arrival = json.loads(_checked(_path(served, ref["path"]), ref["sha256"]))
            records = event["records"]
            if not records:
                continue
            relative = f"{BUNDLES}/{records['bundle_id']}/manifest.json"
            data = _checked(_path(root, relative), records["manifest_sha256"])
            expected = {f["path"]: f["sha256"] for f in arrival["input_fingerprints"]}[relative]
            target = source / relative
            if records["manifest_sha256"] == expected:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            else:
                manifest = json.loads(data)
                _original_records(manifest, catalog_path.parent, waves[event["event_id"]])
                _write_json(target, manifest)
                _checked(target, expected)

        fresh = export_arrivals(source_root=source, output_root=source, config_path=config)
        verify_full_export(fresh)
        for event in index["events"]:
            ref = event["arrivals"]
            _checked(source / ref["path"], ref["sha256"])
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(destination)
        fresh.rename(destination)
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", required=True, type=Path)
    print(replay_arrivals(Path(__file__).resolve().parents[2], parser.parse_args().output_root))
