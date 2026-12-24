from __future__ import annotations

import json
import subprocess
from hashlib import sha256
from pathlib import Path

import pytest

from scripts.release_inventory import ALLOWLIST_PATH, inventory, load_allowlist


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(("git", "-C", str(repo), *args), text=True).strip()


def put(repo: Path, path: str, data: bytes) -> None:
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


def commit(repo: Path) -> str:
    git(repo, "add", ".")
    git(
        repo,
        "-c",
        "user.name=Synthetic Test",
        "-c",
        "user.email=test@example.org",
        "-c",
        "commit.gpgsign=false",
        "-c",
        "core.hooksPath=/dev/null",
        "commit",
        "-qm",
        "test",
    )
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    return tmp_path


def test_inventory_pins_commit_and_does_not_follow_symlinks(repo: Path) -> None:
    put(repo, "data/raw/trace.txt", b"hello\n")
    (repo / "raw-link").symlink_to("/do/not/follow")
    revision = commit(repo)
    initial = inventory(repo, revision)
    put(repo, "data/raw/trace.txt", b"dirty")
    put(repo, "ignored-untracked.txt", b"untracked")
    assert inventory(repo, revision) == initial
    assert initial["commit"] == revision
    rows = {row["path"]: row for row in initial["files"]}
    assert set(rows) == {"data/raw/trace.txt", "raw-link"}
    trace = rows["data/raw/trace.txt"]
    assert trace["bytes"] == 6
    assert trace["sha256"] == "5891b5b522d5df086d0ff0b110fbd9d21bb4fc7163af34d08286a2e846f6be03"
    assert trace["disposition"] == "withhold"
    assert rows["raw-link"]["disposition"] == "withhold"
    assert rows["raw-link"]["bytes"] == 14
    assert "/do/not/follow" not in repr(initial)


def approval(**changes: str) -> dict[str, str]:
    return {
        "path": "data/processed/approved.csv",
        "sha256": sha256(b"synthetic").hexdigest(),
        "source": "https://example.org/synthetic",
        "version": "v1",
        "terms": "CC0-1.0",
        "credit": "Synthetic test authors",
        **changes,
    }


def policy(*entries: dict[str, str]) -> bytes:
    return json.dumps({"schema_version": 1, "files": entries}).encode()


def test_approval_applies_only_to_exact_committed_regular_path_and_hash(repo: Path) -> None:
    approved = approval()
    put(repo, approved["path"], b"synthetic")
    put(repo, "data/processed/other.csv", b"synthetic")
    put(repo, "data/processed/changed.csv", b"new")
    (repo / "data/processed/link.csv").symlink_to("approved.csv")
    put(
        repo,
        ALLOWLIST_PATH,
        policy(
            approved,
            approval(path="data/processed/changed.csv"),
            approval(path="data/processed/link.csv", sha256=sha256(b"approved.csv").hexdigest()),
        ),
    )
    revision = commit(repo)
    put(repo, ALLOWLIST_PATH, policy())
    files = {row["path"]: row for row in inventory(repo, revision)["files"]}
    assert files[approved["path"]]["disposition"] == "approved"
    assert files[approved["path"]]["source"] == approved["source"]
    assert files["data/processed/other.csv"]["disposition"] == "withhold"
    assert files["data/processed/changed.csv"]["disposition"] == "withhold"
    assert files["data/processed/link.csv"]["disposition"] == "withhold"


@pytest.mark.parametrize(
    "raw",
    [
        b'{"schema_version":1,"schema_version":1,"files":[]}',
        b'{"schema_version":true,"files":[]}',
        b'{"schema_version":1.0,"files":[]}',
        b'{"schema_version":1,"files":[],"extra":null}',
        b'{"schema_version":1,"files":{}}',
        b'{"schema_version":1,"files":[false]}',
        policy(approval(), approval()),
        policy(approval(extra="invalid")),
        policy(approval(sha256="0" * 63)),
        policy(approval(terms="unknown")),
        policy(approval(source="https://user:password@example.org/source")),
        *(
            policy(approval(path=path))
            for path in (
                "../out",
                "/absolute",
                "data/../x",
                "data//x",
                "data/./x",
                "data\\x",
                "data/*",
                "C:/x",
                "data/.git/config",
                "data/trace\n",
            )
        ),
    ],
)
def test_invalid_approval_policy_is_rejected(raw: bytes) -> None:
    with pytest.raises(ValueError):
        load_allowlist(raw)


def test_pinned_inventory_ignores_replacement_objects(repo: Path) -> None:
    put(repo, "first.txt", b"original")
    original = commit(repo)
    put(repo, "second.txt", b"replacement")
    replacement = commit(repo)
    git(repo, "replace", original, replacement)
    assert [row["path"] for row in inventory(repo, original)["files"]] == ["first.txt"]


def test_private_paths_and_known_products_stay_withheld(repo: Path) -> None:
    paths = (
        "docs/data-sources.md",
        "artifacts/provenance/source-manifest.csv",
        "artifacts/eda/shared/run-v1/raw-traces.csv",
        "artifacts/eda/story/followups/run-v2/signal-windows.csv",
        "artifacts/logs/runs/private/evidence.csv",
    )
    for path in paths:
        put(repo, path, b"synthetic")
    put(repo, ALLOWLIST_PATH, policy(approval(path=paths[-1])))
    rows = {row["path"]: row for row in inventory(repo, commit(repo))["files"]}
    assert all(rows[path]["disposition"] == "withhold" for path in paths)
    assert "raw_trace" in rows[paths[2]]["privacy_flags"]
    assert "derived_signal" in rows[paths[3]]["privacy_flags"]
    assert "internal_run" in rows[paths[4]]["privacy_flags"]
    assert rows[paths[2]]["terms"] == "unknown"
    assert rows[paths[3]]["version"] == "run-v2"
    assert rows[paths[1]]["provenance_reference"] == "docs/data-sources.md"
    assert rows[paths[0]]["reason"] != rows[paths[1]]["reason"]


def test_internal_release_and_local_host_path_markers_override_allowlist(repo: Path) -> None:
    restricted = "artifacts/releases/story-jma-replay-v1.json"
    local = "data/processed/example.csv"
    marker = b"/Users/synthetic-person/confidential"
    put(repo, restricted, b"synthetic")
    put(repo, local, marker)
    put(
        repo,
        ALLOWLIST_PATH,
        policy(approval(path=restricted), approval(path=local, sha256=sha256(marker).hexdigest())),
    )
    report = inventory(repo, commit(repo))
    rows = {row["path"]: row for row in report["files"]}
    assert rows[restricted]["disposition"] == rows[local]["disposition"] == "withhold"
    assert "internal_release" in rows[restricted]["privacy_flags"]
    assert "local_host_path_marker" in rows[local]["privacy_flags"]
    assert marker.decode() not in repr(report)


@pytest.mark.parametrize("prefix", ["artifacts/eda/shared/", "artifacts/eda/story/followups/"])
def test_nested_artifact_uses_run_version(repo: Path, prefix: str) -> None:
    path = prefix + "2026-10-05-final/missingness/coastal-missingness.csv"
    put(repo, path, b"synthetic")
    assert inventory(repo, commit(repo))["files"][0]["version"] == "2026-10-05-final"


def test_allowlist_cannot_approve_a_path_missing_from_the_commit(repo: Path) -> None:
    entry = approval()
    put(repo, ALLOWLIST_PATH, policy(entry))
    pinned = commit(repo)
    put(repo, entry["path"], b"synthetic")
    with pytest.raises(
        ValueError, match=r"^allowlist entry is absent from the committed snapshot$"
    ):
        inventory(repo, pinned)


def test_story_station_evidence_flags_native_values(repo: Path) -> None:
    for name in ("signal-windows.csv", "off-grid.csv", "source-qc-reference.csv"):
        put(repo, "artifacts/eda/story/followups/v1/" + name, b"raw_value\n1\n")
    rows = inventory(repo, commit(repo))["files"]
    assert len(rows) == 3
    assert all("native_source_values" in row["privacy_flags"] for row in rows)
    assert all(row["disposition"] == "withhold" for row in rows)
    # A familiar filename is not proof of a provider for changed bytes.
    assert all(row["source"] == "unknown" for row in rows)


def test_changed_geometry_does_not_inherit_public_domain_claim(repo: Path) -> None:
    put(repo, "app/src/demos/story/land-50m.svgpath", b"replacement")
    row = inventory(repo, commit(repo))["files"][0]
    assert row["source"] == row["terms"] == "unknown"
