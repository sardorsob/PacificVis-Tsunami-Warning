"""Inventory a committed snapshot without reading working-tree data or publishing anything."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple, TypedDict, cast
from urllib.parse import urlsplit

ALLOWLIST_PATH = "docs/data/redistribution.json"
REGULAR_MODES = frozenset({"100644", "100755"})
_OID = re.compile(r"(?:[a-f0-9]{40}|[a-f0-9]{64})")
_LOCAL_PATH = re.compile(rb"/(?:Users|home|private/tmp)/|[a-z]:[\\/]Users[\\/]", re.IGNORECASE)
_LAND_BUILDER = "scripts/story/build_atlas_land.py"
_NATURAL_EARTH_TERMS = "https://www.naturalearthdata.com/about/terms-of-use/"
_VISUAL_LAND = {
    "app/src/demos/story/land-110m.svgpath": (
        "79ef8b74db6bb094104ec68720fa4b71fb0a852876699e37058ef1bc3fa50cbb"
    ),
    "app/src/demos/story/land-50m.svgpath": (
        "4a95a1198c4f4296416d6780311311558ca6c6d0096fb14064271ceafae22f50"
    ),
}
# Reviewed source IDs in the original tables. These are not redistribution grants.
_STATION_SOURCES = {
    "92c64d9d104b905822af6c798c7ef29114b4833bbbd59326035943cbfe30c98d": (
        "IOC/SHOA Valparaíso radar, NOAA CO-OPS Adak and NCEI DART 21418"
    ),
    "ed26677ce0d5e6afe6a455d88aa91a1a80c5e84df9b63fd175aa71fc675f2bf9": "IOC/SHOA Valparaíso radar",
    "bff628b2026f689cf7ae7c8babdc0a72afc4f6a9d53029e8d123b5ff79a6a6c0": "NTWC/UHSLC Saipan",
    "a6f71bec6a39a8d1f969c7bf3278758d07ee8171f5903e382969a2f6c89e08af": (
        "NOAA NCEI DART source excerpts"
    ),
}
_EDA_RUN_PREFIXES = ("artifacts/eda/shared/", "artifacts/eda/story/followups/")


class GitFile(NamedTuple):
    path: str
    mode: str
    oid: str


class Approval(NamedTuple):
    sha256: str
    source: str
    version: str
    terms: str
    credit: str


class Provenance(TypedDict):
    source: str
    version: str
    terms: str
    credit: str


class FileRecord(Provenance):
    path: str
    mode: str
    bytes: int | None
    sha256: str | None
    disposition: str
    reason: str
    provenance_reference: str
    privacy_flags: list[str]


class Inventory(TypedDict):
    schema_version: int
    commit: str
    files: list[FileRecord]


def _git(repo: Path, *args: str) -> tuple[str, ...]:
    return ("git", "--no-replace-objects", "--no-lazy-fetch", "-C", str(repo), *args)


def _git_env() -> dict[str, str]:
    # Prevent inherited Git variables from selecting a different object database or repo.
    return {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


def _git_output(repo: Path, *args: str) -> bytes:
    return subprocess.check_output(_git(repo, *args), env=_git_env(), stderr=subprocess.DEVNULL)


def read_snapshot(repo: Path, revision: str) -> tuple[str, list[GitFile]]:
    """Resolve the revision once and list its tracked leaves, including special modes."""
    commit = (
        _git_output(repo, "rev-parse", "--verify", "--end-of-options", revision + "^{commit}")
        .decode("ascii")
        .strip()
    )
    files: list[GitFile] = []
    for entry in _git_output(repo, "ls-tree", "-r", "-z", commit).split(b"\0")[:-1]:
        metadata, path = entry.split(b"\t", 1)
        mode, _, oid = metadata.decode("ascii").split()
        files.append(GitFile(os.fsdecode(path), mode, oid))
    return commit, sorted(files, key=lambda file: file.path)


def read_blob(repo: Path, oid: str) -> bytes:
    """Read raw data for an exact local Git blob, without invoking checkout filters."""
    if not _OID.fullmatch(oid):
        raise ValueError("expected a full Git object ID")
    return _git_output(repo, "cat-file", "blob", oid)


def _blobs(repo: Path, files: list[GitFile]) -> Iterator[tuple[GitFile, bytes | None]]:
    with subprocess.Popen(
        _git(repo, "cat-file", "--batch"),
        env=_git_env(),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as process:
        assert process.stdin is not None and process.stdout is not None
        for file in files:
            if file.mode == "160000":
                yield file, None
                continue
            oid = file.oid.encode("ascii")
            process.stdin.write(oid + b"\n")
            process.stdin.flush()
            header = process.stdout.readline().split()
            if len(header) != 3 or header[:2] != [oid, b"blob"]:
                raise ValueError("cannot read a tracked Git blob")
            size = int(header[2])
            blob = process.stdout.read(size)
            if len(blob) != size or process.stdout.read(1) != b"\n":
                raise ValueError("incomplete tracked Git blob")
            yield file, blob
        process.stdin.close()
        if process.wait() != 0:
            raise ValueError("Git blob reader failed")


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field in redistribution allowlist")
        result[key] = value
    return result


def _safe_path(path: str) -> bool:
    return bool(path) and not (
        any(not char.isprintable() or char in '\\:*?[]<>"|' for char in path)
        or any(
            part in {"", ".", ".."} or part.casefold() == ".git" or part.endswith((" ", "."))
            for part in path.split("/")
        )
    )


def load_allowlist(raw: bytes) -> dict[str, Approval]:
    """Validate an explicit file-level policy; never derive approvals from ledgers."""
    document: object = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    if not isinstance(document, dict):
        raise ValueError("allowlist must be an object")
    policy = cast(dict[str, object], document)
    version = policy.get("schema_version")
    entries = policy.get("files")
    if set(policy) != {"schema_version", "files"} or type(version) is not int or version != 1:
        raise ValueError("unknown allowlist schema")
    if not isinstance(entries, list):
        raise ValueError("allowlist files must be an array")

    approvals: dict[str, Approval] = {}
    for entry in cast(list[object], entries):
        if not isinstance(entry, dict):
            raise ValueError("allowlist entries must be objects")
        row = cast(dict[str, object], entry)
        if set(row) != {"path", *Approval._fields}:
            raise ValueError("allowlist entry has missing or unknown fields")
        if not all(
            isinstance(value, str)
            and value
            and value.strip() == value
            and all(char.isprintable() for char in value)
            and value.casefold() not in {"unknown", "unreviewed", "n/a", "none"}
            and not _LOCAL_PATH.search(value.encode())
            for value in row.values()
        ):
            raise ValueError("allowlist fields must be nonempty, known strings")
        strings = cast(dict[str, str], row)
        path = strings["path"]
        if not _safe_path(path) or path in approvals:
            raise ValueError("invalid or duplicate allowlist path")
        sha256, source, version, terms, credit = (strings[key] for key in Approval._fields)
        if not re.fullmatch("[a-f0-9]{64}", sha256):
            raise ValueError("invalid allowlist SHA-256")
        url = urlsplit(source)
        if url.scheme not in {"http", "https"} or not url.hostname or url.username is not None:
            raise ValueError("allowlist source must be an HTTP(S) URL without credentials")
        approvals[path] = Approval(sha256, source, version, terms, credit)
    return approvals


def _classification(file: GitFile) -> tuple[str, list[str], str, bool]:
    path = file.path
    lower = path.casefold()
    parts = lower.split("/")
    name = parts[-1]
    source_guide = "docs/data-sources.md"
    if file.mode not in REGULAR_MODES:
        return "non-regular Git entry", ["non_regular_entry"], "unknown", False
    if not _safe_path(path):
        return "unsafe path; never include in a release", ["unsafe_path"], "unknown", False
    if lower.startswith("artifacts/logs/") or (
        lower.startswith("artifacts/") and "evaluation" in parts
    ):
        return "internal run or evaluation evidence", ["internal_run"], "unknown", False
    if lower.startswith("artifacts/releases/"):
        return (
            "internal release record, not a publication grant",
            ["internal_release"],
            source_guide,
            False,
        )
    if parts[0] in {"context", ".agents", ".codex"} or any(
        part in {"private", "secrets", "credentials", "holdout", "reserved"}
        or part.startswith((".env", "id_rsa", "id_ed25519"))
        or part.endswith((".pem", ".key", ".p12"))
        for part in parts
    ):
        return "private or reserved path", ["possible_private_material"], "unknown", False
    if lower == source_guide:
        return "provenance guide, not a grant of reuse rights", [], source_guide, False
    if lower == ALLOWLIST_PATH:
        return "local policy metadata, not a data release", [], source_guide, False
    if path in _VISUAL_LAND:
        return "reserved land asset path; contents require verification", [], "unknown", True
    if path == _LAND_BUILDER:
        return "generator code, not Natural Earth data", [], source_guide, False
    if lower.startswith("artifacts/provenance/") or "manifest" in name:
        return (
            "manifest may contain internal paths or references, not reuse permissions",
            ["possible_internal_references"],
            source_guide,
            False,
        )
    if name == "raw-traces.csv":
        return (
            "source excerpts need exact upstream clearance",
            ["raw_trace"],
            source_guide,
            True,
        )
    if name == "signal-windows.csv":
        return (
            "derived windows contain native source values needing exact upstream clearance",
            ["derived_signal", "native_source_values"],
            source_guide,
            True,
        )
    if lower.startswith(_EDA_RUN_PREFIXES[1]) and name in {
        "off-grid.csv",
        "source-qc-reference.csv",
    }:
        return (
            "station evidence contains native source values needing exact upstream clearance",
            ["native_source_values"],
            source_guide,
            True,
        )
    if lower.startswith("data/raw/"):
        return "raw content needs exact upstream clearance", ["raw_data"], source_guide, True
    if lower.startswith(("artifacts/", "data/", "public/data/", "docs/data/examples/")):
        return (
            "data or derived artifact has no exact clearance",
            ["derived_or_data"],
            source_guide,
            True,
        )
    return "outside data approval scope", [], "unknown", False


def inventory(repo: Path, revision: str) -> Inventory:
    commit, files = read_snapshot(repo, revision)
    policy = next((file for file in files if file.path == ALLOWLIST_PATH), None)
    if policy is not None and policy.mode not in REGULAR_MODES:
        raise ValueError("allowlist must be a regular committed file")
    approvals = load_allowlist(read_blob(repo, policy.oid)) if policy else {}
    if approvals.keys() - {file.path for file in files}:
        raise ValueError("allowlist entry is absent from the committed snapshot")
    records: list[FileRecord] = []
    for file, blob in _blobs(repo, files):
        digest = hashlib.sha256(blob).hexdigest() if blob is not None else None
        approval = approvals.get(file.path)
        reason, flags, reference, eligible = _classification(file)
        if blob is not None and _LOCAL_PATH.search(blob):
            flags.append("local_host_path_marker")
            if eligible:
                reason = "possible local host path in committed bytes"
                eligible = False
        provenance: Provenance = {
            "source": "unknown",
            "version": "unknown",
            "terms": "unknown",
            "credit": "unknown",
        }
        if file.path == "docs/data-sources.md":
            provenance.update(source="Tsunami-Warning-Times", version=commit)
        elif file.path.startswith("artifacts/provenance/"):
            provenance.update(source="Tsunami-Warning-Times acquisition and source ledgers")
            provenance["version"] = commit
        else:
            for prefix in _EDA_RUN_PREFIXES:
                if file.path.startswith(prefix):
                    run, separator, _ = file.path.removeprefix(prefix).partition("/")
                    if separator:
                        provenance["version"] = run
                    break
        if digest and digest in _STATION_SOURCES:
            provenance.update(source=_STATION_SOURCES[digest])
        elif digest and _VISUAL_LAND.get(file.path) == digest:
            reference = _LAND_BUILDER
            provenance.update(
                source="Natural Earth land polygons (visual-only derivative)",
                version="4.1.0",
                terms=f"Upstream public domain, as recorded by the builder: {_NATURAL_EARTH_TERMS}",
                credit="Made with Natural Earth",
            )
        elif file.path == _LAND_BUILDER:
            provenance.update(
                source="Tsunami-Warning-Times generator for Natural Earth land fills",
                version=commit,
            )
        approved = False
        if eligible and approval is not None and approval.sha256 == digest:
            approved = True
            reason = "exact redistribution allowlist match"
            reference = ALLOWLIST_PATH
            provenance = {
                "source": approval.source,
                "version": approval.version,
                "terms": approval.terms,
                "credit": approval.credit,
            }
        elif eligible and approval is not None:
            reason = "committed blob does not match redistribution allowlist SHA-256"
        records.append(
            {
                "path": file.path,
                "mode": file.mode,
                "bytes": len(blob) if blob is not None else None,
                "sha256": digest,
                "disposition": "approved" if approved else "withhold",
                "reason": reason,
                "provenance_reference": reference,
                "privacy_flags": [*flags, "not_comprehensive_privacy_review"],
                **provenance,
            }
        )
    return {"schema_version": 1, "commit": commit, "files": records}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision", help="local Git commit or revision to inventory")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args()
    repo: Path = args.repo
    revision: str = args.revision
    try:
        print(json.dumps(inventory(repo, revision), indent=2, sort_keys=True))
    except (OSError, subprocess.CalledProcessError):
        parser.exit(1, "Inventory failed: could not read local Git snapshot\n")
    except ValueError as exc:
        parser.exit(1, f"Inventory failed: {exc}\n")


if __name__ == "__main__":
    main()
