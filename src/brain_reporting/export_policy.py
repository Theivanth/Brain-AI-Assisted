"""Fail-closed export declarations for the separate cloud development plane.

A declaration is a user's data classification, not automated de-identification.
Hospital-derived data (including de-identified data) stays on premise.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable, Mapping
from urllib.parse import urlsplit

from .provenance import ProvenanceError, create_manifest, verify_manifest


ALLOWED_CLASSIFICATIONS = frozenset({"synthetic", "public_non_patient"})
ALLOWED_DESTINATIONS = frozenset({"kaggle", "huggingface"})
EXPORT_SCHEMA = "brain-reporting.export.v1"


class ExportPolicyError(ProvenanceError):
    """An export is not authorized by the project's data boundary."""


def _validate_declaration(declaration: Mapping[str, Any]) -> None:
    expected = {"schema_version", "classification", "origin", "source_uri", "source_revision"}
    if set(declaration) != expected or declaration["schema_version"] != EXPORT_SCHEMA:
        raise ExportPolicyError("Missing or unsupported export declaration")
    if not isinstance(declaration["classification"], str) or declaration["classification"] not in ALLOWED_CLASSIFICATIONS:
        raise ExportPolicyError("Only synthetic and public_non_patient development material can be exported")
    for field in ("origin", "source_uri", "source_revision"):
        value = declaration[field]
        if not isinstance(value, str) or not value.strip() or any(ord(char) < 32 for char in value):
            raise ExportPolicyError(f"A nonempty {field} is required")
    uri = urlsplit(declaration["source_uri"])
    if uri.scheme not in {"https", "http", "project", "hf", "kaggle"}:
        raise ExportPolicyError("Source URI must identify a public source or logical project source")
    if not uri.netloc or uri.username or uri.password or uri.query or uri.fragment:
        raise ExportPolicyError("Source URI cannot contain credentials, query strings, or fragments")


def create_export_manifest(
    root: str | Path,
    files: Iterable[str],
    *,
    classification: str,
    source_uri: str,
    source_revision: str,
    origin: str,
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    declaration = {
        "schema_version": EXPORT_SCHEMA,
        "classification": classification,
        "origin": origin,
        "source_uri": source_uri,
        "source_revision": source_revision,
    }
    _validate_declaration(declaration)
    extra = dict(metadata or {})
    if "export" in extra:
        raise ExportPolicyError("Export metadata cannot override the export declaration")
    return create_manifest(root, files, metadata={**extra, "export": declaration})


def verify_export_manifest(
    root: str | Path, manifest: Mapping[str, Any], destination: str,
) -> list[Path]:
    if not isinstance(destination, str) or destination not in ALLOWED_DESTINATIONS:
        raise ExportPolicyError("Unsupported external destination")
    verified = verify_manifest(root, manifest)
    declaration = manifest["metadata"].get("export")
    if not isinstance(declaration, dict):
        raise ExportPolicyError("An explicit export declaration is required")
    _validate_declaration(declaration)
    return verified
