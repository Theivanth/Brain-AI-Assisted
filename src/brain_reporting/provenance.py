"""Content-addressed provenance records with explicit, local file selection.

Hashes detect accidental modification; they are not signatures or approval records.
Paths in a manifest are relative to a caller-provided root, never host paths.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import stat
import subprocess
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping


SCHEMA_VERSION = "brain-reporting.manifest.v1"


class ProvenanceError(ValueError):
    """A provenance record or one of its files failed validation."""


def _is_link(path: Path) -> bool:
    if path.is_symlink():
        return True
    try:
        attributes = getattr(path.lstat(), "st_file_attributes", 0)
    except FileNotFoundError:
        return False
    return bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


def canonical_json(value: Any) -> bytes:
    """Stable UTF-8 representation; non-JSON values and nonfinite numbers fail."""
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def canonical_json_hash(value: Any) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()


def sha256_file(path: str | Path) -> str:
    """Hash a regular file, rejecting links and detectable concurrent changes."""
    target = Path(path)
    if _is_link(target):
        raise ProvenanceError("Symbolic links and junctions are not permitted")
    digest = hashlib.sha256()
    with target.open("rb") as handle:
        before = os.fstat(handle.fileno())
        if not stat.S_ISREG(before.st_mode):
            raise ProvenanceError("Only regular files are permitted")
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
        after = os.fstat(handle.fileno())
    if (before.st_size, before.st_mtime_ns, before.st_ino) != (
        after.st_size, after.st_mtime_ns, after.st_ino
    ):
        raise ProvenanceError("File changed while hashing")
    return digest.hexdigest()


def safe_relative_path(root: str | Path, relative: str) -> Path:
    """Resolve one portable relative filename, refusing traversal and links."""
    if not isinstance(relative, str) or not relative:
        raise ProvenanceError("A nonempty relative path is required")
    if "\\" in relative or ":" in relative or "\x00" in relative:
        raise ProvenanceError("Use portable relative paths with forward slashes")
    parts = relative.split("/")
    if any(part in ("", ".", "..") or part.endswith((" ", ".")) for part in parts):
        raise ProvenanceError("Empty, traversal, or ambiguous path components are forbidden")
    if any(any(char in part for char in '*?[]<>|"') for part in parts):
        raise ProvenanceError("Wildcards and nonportable filenames are forbidden")
    if PurePosixPath(relative).is_absolute():
        raise ProvenanceError("Absolute paths are forbidden")
    base = Path(root).absolute()
    if _is_link(base):
        raise ProvenanceError("Manifest root cannot be a link or junction")
    base = base.resolve(strict=True)
    if not base.is_dir():
        raise ProvenanceError("Manifest root must be a directory")
    candidate = base
    for part in parts:
        # Windows device paths must not become file handles even on another OS.
        if re.fullmatch(r"(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?", part):
            raise ProvenanceError("Device filenames are forbidden")
        candidate = candidate / part
        if _is_link(candidate):
            raise ProvenanceError("Symbolic links and junctions are forbidden")
    resolved = candidate.resolve(strict=True)
    if not resolved.is_relative_to(base):
        raise ProvenanceError("File escapes the manifest root")
    if not resolved.is_file():
        raise ProvenanceError("Manifest entries must be regular files")
    return resolved


def _file_records(root: str | Path, files: Iterable[str]) -> list[dict[str, Any]]:
    if isinstance(files, (str, bytes)):
        raise ProvenanceError("Provide a list of exact relative filenames")
    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    for name in files:
        path = safe_relative_path(root, name)
        folded = name.casefold()
        if folded in seen:
            raise ProvenanceError("Duplicate or case-colliding manifest paths")
        seen.add(folded)
        records.append({"path": name, "sha256": sha256_file(path), "size_bytes": path.stat().st_size})
    if not records:
        raise ProvenanceError("A manifest must contain at least one file")
    return sorted(records, key=lambda record: record["path"])


def create_manifest(
    root: str | Path, files: Iterable[str], *, metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a new hash-sealed manifest from an explicit selection of files."""
    payload = {
        "schema_version": SCHEMA_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "files": _file_records(root, files),
        # JSON round-trip prevents callers subsequently mutating nested metadata.
        "metadata": json.loads(canonical_json(dict(metadata or {}))),
    }
    return {**payload, "manifest_sha256": canonical_json_hash(payload)}


def write_manifest(path: str | Path, manifest: Mapping[str, Any]) -> None:
    """Write once; an existing record is never silently overwritten."""
    _validate_manifest_structure(manifest)
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as handle:
        handle.write(canonical_json(dict(manifest)) + b"\n")


def _validate_manifest_structure(manifest: Mapping[str, Any]) -> None:
    if not isinstance(manifest, Mapping):
        raise ProvenanceError("Manifest must be a JSON object")
    expected = {"schema_version", "created_at", "files", "metadata", "manifest_sha256"}
    if set(manifest) != expected:
        raise ProvenanceError("Unexpected or missing manifest fields")
    if manifest["schema_version"] != SCHEMA_VERSION:
        raise ProvenanceError("Unsupported manifest schema")
    if not isinstance(manifest["metadata"], dict):
        raise ProvenanceError("Manifest metadata must be an object")
    try:
        created = datetime.fromisoformat(manifest["created_at"])
        if created.tzinfo is None:
            raise ValueError("Missing timezone")
    except (TypeError, ValueError) as exc:
        raise ProvenanceError("Invalid manifest timestamp") from exc
    supplied = manifest["manifest_sha256"]
    payload = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    if not isinstance(supplied, str) or supplied != canonical_json_hash(payload):
        raise ProvenanceError("Manifest content hash mismatch")
    if not isinstance(manifest["files"], list) or not manifest["files"]:
        raise ProvenanceError("Manifest must list exact files")
    for record in manifest["files"]:
        if not isinstance(record, dict) or set(record) != {"path", "sha256", "size_bytes"}:
            raise ProvenanceError("Invalid file record")
        if not isinstance(record["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", record["sha256"]):
            raise ProvenanceError("Invalid SHA-256 digest")
        if type(record["size_bytes"]) is not int or record["size_bytes"] < 0:
            raise ProvenanceError("Invalid file size")


def verify_manifest(root: str | Path, manifest: Mapping[str, Any]) -> list[Path]:
    """Verify the manifest seal and every byte; return only verified selections."""
    _validate_manifest_structure(manifest)
    records = _file_records(root, [record["path"] for record in manifest["files"]])
    if records != manifest["files"]:
        raise ProvenanceError("File content, size, or manifest ordering mismatch")
    return [safe_relative_path(root, record["path"]) for record in records]


def read_manifest(path: str | Path) -> dict[str, Any]:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    _validate_manifest_structure(value)
    return value


def _git_output(repo_dir: Path, *args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", "-C", str(repo_dir), *args], check=True, capture_output=True,
            text=True, timeout=10,
        )
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip()


def capture_run_context(
    repo_dir: str | Path, *, config: Mapping[str, Any], seed: int,
) -> dict[str, Any]:
    """Record code, environment, seed and configuration digest without secrets.

    Configuration contents and environment variables are intentionally omitted.
    Store the exact nonsecret configuration as a separately hashed run artifact.
    Package versions describe the environment; they are not a dependency lock.
    """
    if type(seed) is not int or seed < 0:
        raise ProvenanceError("Seed must be a nonnegative integer")
    repo = Path(repo_dir)
    commit = _git_output(repo, "rev-parse", "HEAD")
    status = _git_output(repo, "status", "--porcelain", "--untracked-files=normal")
    packages = sorted(
        ({"name": dist.metadata.get("Name", "unknown"), "version": dist.version}
         for dist in importlib.metadata.distributions()),
        key=lambda item: (item["name"].casefold(), item["version"]),
    )
    return {
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "git": {"commit": commit, "dirty": bool(status) if status is not None else None},
        "python": {"version": platform.python_version(), "implementation": platform.python_implementation()},
        "platform": {"system": platform.system(), "release": platform.release(), "machine": platform.machine()},
        "packages": packages,
        "config_sha256": canonical_json_hash(dict(config)),
        "seed": seed,
        "determinism": "Seed recorded; backend-specific deterministic settings must be recorded by each runner.",
    }
