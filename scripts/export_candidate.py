"""Rehearse a local code-only release from a reviewed, immutable Git snapshot."""

import argparse
import hashlib
import json
import re
import stat
import subprocess
from pathlib import Path
from typing import cast

from scripts.release_inventory import read_blob, read_snapshot

MANIFEST = "docs/data/candidate-code.json"
CODE_PATHS = frozenset({
    "docs/data/candidate-guide.md",
    "pipeline/__init__.py",
    "pipeline/atlas_dataset.py",
    "scripts/story/atlas_mcp.py",
    "scripts/story/query_dataset.py",
})
REGULAR_MODES = {"100644", "100755"}
COMMIT_ID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
SHA256 = re.compile(r"[0-9a-f]{64}")
# This is a backstop for obvious indicators; review of the approved bytes is required.
PRIVATE_MARKERS = re.compile(
    rb"""(?i)/(?:Users|home|private|tmp|var/folders)/
    |[a-z]:[\\/]+(?:Users|Documents[ ]and[ ]Settings)[\\/]+
    |-----BEGIN[ ](?:[A-Z]+[ ])*PRIVATE[ ]KEY-----
    |\b(?:gh[pousr]_[a-z0-9]{20,}|github_pat_[a-z0-9_]{20,}|AKIA[A-Z0-9]{16})
    |\b[a-z0-9_.%+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}\b
    |\b[0-9a-f]{128}\b
    |\b(?:api[-_]?key|access[-_]?token|client[-_]?secret|password)["']?\s*[:=]\s*["'][^"'\r\n]+["']""",
    re.VERBOSE,
)


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("candidate allowlist contains a duplicate JSON key")
    return result


def _approvals(raw: bytes) -> dict[str, str]:
    document: object = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    if not isinstance(document, dict):
        raise ValueError("invalid candidate allowlist object")
    fields = cast(dict[str, object], document)
    version, rows = fields.get("schema_version"), fields.get("files")
    if fields.keys() != {"schema_version", "files"} or type(version) is not int or version != 1:
        raise ValueError("invalid candidate allowlist schema")
    if not isinstance(rows, list):
        raise ValueError("candidate allowlist files must be an array")
    approvals: dict[str, str] = {}
    for row in cast(list[object], rows):
        if not isinstance(row, dict):
            raise ValueError("invalid candidate allowlist file entry")
        entry = cast(dict[str, object], row)
        path, digest = entry.get("path"), entry.get("sha256")
        if (
            entry.keys() != {"path", "sha256"}
            or not isinstance(path, str)
            or path not in CODE_PATHS
        ):
            raise ValueError("candidate allowlist contains an unapproved path or field")
        if path in approvals:
            raise ValueError("candidate allowlist contains a duplicate path")
        if not isinstance(digest, str) or SHA256.fullmatch(digest) is None:
            raise ValueError("candidate allowlist requires a lowercase SHA-256")
        approvals[path] = digest
    if approvals.keys() != CODE_PATHS:
        raise ValueError("candidate allowlist must contain every reviewed path")
    return approvals


def _safe_destination(repo: Path, output: Path) -> Path:
    if ".." in output.parts:
        raise ValueError("output may not contain parent-directory components")
    output = output.absolute()
    for parent in reversed(output.parents):
        if not stat.S_ISDIR(parent.lstat().st_mode):
            raise ValueError("output parents must be existing directories, not symlinks")
        if parent.samefile(repo):
            raise ValueError("output must be outside the source repository")
    return output


def export_candidate(repo: Path, commit: str, output: Path) -> tuple[str, ...]:
    """Write only reviewed bytes to a new directory and verify the exact output."""
    if COMMIT_ID.fullmatch(commit) is None:
        raise ValueError("export requires a full lowercase commit object ID")
    resolved, snapshot = read_snapshot(repo, commit)
    if resolved != commit:
        raise ValueError("export requires an exact commit object ID")
    entries = {entry.path: entry for entry in snapshot}
    manifest = entries.get(MANIFEST)
    if manifest is None or manifest.mode not in REGULAR_MODES:
        raise ValueError("candidate allowlist must be a regular file in the pinned commit")
    approved = _approvals(read_blob(repo, manifest.oid))
    payload: dict[str, bytes] = {}
    for name in sorted(approved):
        entry = entries.get(name)
        if entry is None or entry.mode not in REGULAR_MODES:
            raise ValueError(f"approved path is absent or not a regular file: {name}")
        data = read_blob(repo, entry.oid)
        if hashlib.sha256(data).hexdigest() != approved[name]:
            raise ValueError(f"candidate allowlist SHA-256 mismatch: {name}")
        if PRIVATE_MARKERS.search(data) or b"\0" in data:
            raise ValueError(f"possible private material or binary content: {name}")
        payload[name] = data

    output = _safe_destination(repo, output)
    output.mkdir(mode=0o700)
    for name, data in payload.items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(data)

    expected_dirs = {parent for name in payload for parent in Path(name).parents} - {Path(".")}
    directories: set[Path] = set()
    files: set[str] = set()
    for path in output.rglob("*"):
        relative = path.relative_to(output)
        mode = path.lstat().st_mode
        if stat.S_ISDIR(mode):
            directories.add(relative)
        elif stat.S_ISREG(mode) and relative.as_posix() in payload:
            name = relative.as_posix()
            if path.read_bytes() != payload[name]:
                raise ValueError(f"export verification found changed bytes: {name}")
            files.add(name)
        else:
            raise ValueError("export verification found an unexpected entry")
    if files != payload.keys() or directories != expected_dirs:
        raise ValueError("export verification found missing or unexpected paths")
    return tuple(payload)


def main() -> int:
    """Run an offline export from this repository."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", required=True, help="full lowercase Git commit object ID")
    parser.add_argument("--output", required=True, type=Path, help="new directory outside the repo")
    args = parser.parse_args()
    commit: str = args.commit
    output: Path = args.output
    try:
        exported = export_candidate(Path(__file__).resolve().parents[1], commit, output)
    except (OSError, subprocess.CalledProcessError, ValueError) as exc:
        parser.exit(2, f"Candidate export refused: {exc}\n")
    print(f"Exported and verified {len(exported)} reviewed files from {commit}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
