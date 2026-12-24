"""Integration checks for the offline candidate export."""

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from scripts.export_candidate import export_candidate

MANIFEST = "docs/data/candidate-code.json"
FILES = {
    "pipeline/__init__.py": b"",
    "pipeline/atlas_dataset.py": b"# atlas\n",
    "scripts/story/query_dataset.py": b"# CLI\n",
    "scripts/story/atlas_mcp.py": b"# MCP\n",
    "docs/data/candidate-guide.md": b"# Candidate guide\n",
}


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def commit(repo: Path) -> str:
    git(repo, "add", "-A")
    git(
        repo,
        "-c", "user.name=Test",
        "-c", "user.email=test@example.invalid",
        "-c", "commit.gpgsign=false",
        "-c", "core.hooksPath=/dev/null",
        "commit", "-m", "Synthetic snapshot",
    )
    return git(repo, "rev-parse", "HEAD")


def put(repo: Path, name: str, data: bytes) -> None:
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def manifest_rows(files: dict[str, bytes]) -> list[dict[str, str]]:
    return [
        {"path": name, "sha256": hashlib.sha256(data).hexdigest()}
        for name, data in files.items()
    ]


def put_manifest(repo: Path, rows: list[dict[str, str]]) -> None:
    put(repo, MANIFEST, json.dumps({"schema_version": 1, "files": rows}).encode())


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path.resolve() / "repo"
    path.mkdir()
    git(path, "init", "-q")
    put(path, ".gitignore", b"local-bait/\n")
    for name, data in FILES.items():
        put(path, name, data)
    put_manifest(path, manifest_rows(FILES))
    return path


def test_exports_only_reviewed_files_from_the_pinned_snapshot(repo: Path) -> None:
    put(repo, "historical-private.txt", b"private-history-bait")
    commit(repo)
    (repo / "historical-private.txt").unlink()
    put(repo, "data/observations.csv", b"tracked-data-bait")
    put(repo, "local-bait/token.txt", b"ignored-bait")
    pinned = commit(repo)
    put(repo, "pipeline/atlas_dataset.py", b"# later commit\n")
    commit(repo)
    put(repo, MANIFEST, b"uncommitted manifest")
    output = repo.parent / "candidate"

    assert export_candidate(repo, pinned, output) == tuple(sorted(FILES))

    assert {
        path.relative_to(output).as_posix(): path.read_bytes()
        for path in output.rglob("*") if path.is_file()
    } == FILES
    assert not (output / ".git").exists()
    assert (repo / MANIFEST).read_bytes() == b"uncommitted manifest"
    assert (repo / "local-bait/token.txt").read_bytes() == b"ignored-bait"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ("stale", "SHA-256 mismatch"),
        ("duplicate", "duplicate path"),
        ("duplicate-key", "duplicate JSON key"),
        ("omitted", "every reviewed path"),
        ("other-file", "unapproved path"),
        ("wildcard", "unapproved path"),
        ("traversal", "unapproved path"),
        ("git-internal", "unapproved path"),
    ],
)
def test_refuses_invalid_allowlists(repo: Path, change: str, message: str) -> None:
    rows = manifest_rows(FILES)
    if change == "stale":
        rows[0]["sha256"] = "0" * 64
    elif change == "duplicate":
        rows.append(rows[0])
    elif change == "omitted":
        rows.pop()
    elif change != "duplicate-key":
        unapproved = {
            "other-file": "README.md",
            "wildcard": "scripts/story/*.py",
            "traversal": "../outside.py",
            "git-internal": ".git/config",
        }[change]
        rows.append({"path": unapproved, "sha256": "0" * 64})
    put_manifest(repo, rows)
    if change == "duplicate-key":
        path = repo / MANIFEST
        path.write_bytes(
            path.read_bytes().replace(b'"schema_version"', b'"extra":0,"extra":1,"schema_version"')
        )
    pinned = commit(repo)
    output = repo.parent / "candidate"

    with pytest.raises(ValueError, match=message):
        export_candidate(repo, pinned, output)

    assert not output.exists()


@pytest.mark.parametrize("name", ["pipeline/atlas_dataset.py", "pipeline", MANIFEST])
def test_refuses_symlinks_in_the_pinned_tree(repo: Path, name: str) -> None:
    link = repo / name
    moved = repo.parent / "original"
    link.rename(moved)
    link.symlink_to(moved, target_is_directory=moved.is_dir())
    pinned = commit(repo)
    output = repo.parent / "candidate"

    with pytest.raises(ValueError, match="regular file"):
        export_candidate(repo, pinned, output)

    assert not output.exists()
    assert link.is_symlink()


def test_refuses_existing_output_or_symlink_ancestors(repo: Path) -> None:
    pinned = commit(repo)
    existing = repo.parent / "existing"
    existing.mkdir()
    sentinel = existing / "sentinel"
    sentinel.write_bytes(b"keep")
    alias = repo.parent / "alias"
    alias.symlink_to(existing, target_is_directory=True)

    with pytest.raises(FileExistsError):
        export_candidate(repo, pinned, existing)
    with pytest.raises(FileExistsError):
        export_candidate(repo, pinned, alias)
    with pytest.raises(ValueError, match="not symlinks"):
        export_candidate(repo, pinned, alias / "candidate")
    with pytest.raises(ValueError, match="outside the source repository"):
        export_candidate(repo, pinned, repo / "candidate")

    assert list(existing.iterdir()) == [sentinel]
    assert sentinel.read_bytes() == b"keep"


@pytest.mark.parametrize("revision", ["HEAD", "main", "HEAD^{commit}", "--version"])
def test_refuses_movable_commit_references(repo: Path, revision: str) -> None:
    commit(repo)
    output = repo.parent / "candidate"

    with pytest.raises(ValueError, match="full lowercase commit"):
        export_candidate(repo, revision, output)

    assert not output.exists()


@pytest.mark.parametrize(
    "bait",
    [
        b"# /Users/synthetic/Workspace/private-source.csv\n",
        rb"# C:\Documents and Settings\synthetic\private-source.csv",
        b"# -----BEGIN PRIVATE KEY-----\n",
        b"# -----BEGIN OPENSSH PRIVATE KEY-----\n",
        b"# api_key = 'synthetic-value-not-a-real-key'\n",
        b"# synthetic.contact@example.invalid\n",
        b"# " + b"9a" * 64 + b"\n",
    ],
)
def test_refuses_private_material_even_with_matching_digest(repo: Path, bait: bytes) -> None:
    files = FILES | {"pipeline/atlas_dataset.py": bait}
    put(repo, "pipeline/atlas_dataset.py", bait)
    put_manifest(repo, manifest_rows(files))
    pinned = commit(repo)
    output = repo.parent / "candidate"

    with pytest.raises(ValueError, match="private material"):
        export_candidate(repo, pinned, output)

    assert not output.exists()


def test_allows_a_plain_sha256_value_in_reviewed_code(repo: Path) -> None:
    data = b"# Source SHA-256: " + b"9a" * 32 + b"\n"
    files = FILES | {"pipeline/atlas_dataset.py": data}
    put(repo, "pipeline/atlas_dataset.py", data)
    put_manifest(repo, manifest_rows(files))
    pinned = commit(repo)
    output = repo.parent / "candidate"

    export_candidate(repo, pinned, output)

    assert (output / "pipeline/atlas_dataset.py").read_bytes() == data
