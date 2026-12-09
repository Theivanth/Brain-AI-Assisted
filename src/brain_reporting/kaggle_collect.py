"""Collect one numbered Kaggle GPU run without loading checkpoint objects."""
from __future__ import annotations

import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urljoin, urlsplit

from .export_policy import create_export_manifest, verify_export_manifest
from .provenance import canonical_json_hash, read_manifest, sha256_file, write_manifest


PAYLOAD_FILES = frozenset({"synthetic-volumes.pt", "smoke-checkpoint.pt", "run-spec.json", "runtime.json", "metrics.json"})
EXPECTED_FILES = PAYLOAD_FILES | {"output-manifest.json"}
SUBMISSION_FILES = {"job.py", "kernel-metadata.json", "run-context.json", "config.json"}
VERSION_REF = re.compile(r"([A-Za-z0-9][A-Za-z0-9_-]*)/([A-Za-z0-9][A-Za-z0-9_-]*)/([1-9][0-9]*)")
MAX_FILE_BYTES = 64 * 1024 * 1024


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, value) -> None:
    with path.open("x", encoding="utf-8") as handle:
        json.dump(value, handle, sort_keys=True, indent=2, allow_nan=False)
        handle.write("\n")


def _submitted_spec(folder: Path, kernel_id: str) -> tuple[dict, dict]:
    manifest = read_manifest(folder / "export-manifest.json")
    verify_export_manifest(folder, manifest, "kaggle")
    if {record["path"] for record in manifest["files"]} != SUBMISSION_FILES:
        raise ValueError("Submission must contain exactly the prepared smoke job files")
    metadata = _read_json(folder / "kernel-metadata.json")
    if metadata.get("id") != kernel_id or metadata.get("code_file") != "job.py":
        raise ValueError("Requested kernel does not match the prepared submission")
    if metadata.get("is_private") is not True or metadata.get("enable_internet") is not False or metadata.get("enable_gpu") is not True:
        raise ValueError("Expected a private GPU submission with internet disabled")
    if any(metadata.get(key) != [] for key in ("dataset_sources", "competition_sources", "kernel_sources", "model_sources")):
        raise ValueError("Synthetic smoke submission must not attach external inputs")
    # Parse only the two-line generated header. Never import or execute job.py.
    lines = (folder / "job.py").read_text(encoding="utf-8").splitlines(keepends=True)
    if len(lines) < 3 or lines[0].strip() != "import json":
        raise ValueError("Unrecognized prepared job header")
    tree = ast.parse(lines[1])
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.Assign):
        raise ValueError("Unrecognized RUN_SPEC assignment")
    assignment = tree.body[0]
    value = assignment.value
    if (len(assignment.targets) != 1 or not isinstance(assignment.targets[0], ast.Name)
            or assignment.targets[0].id != "RUN_SPEC" or not isinstance(value, ast.Call)
            or not isinstance(value.func, ast.Attribute) or value.func.attr != "loads"
            or not isinstance(value.func.value, ast.Name) or value.func.value.id != "json"
            or len(value.args) != 1 or value.keywords):
        raise ValueError("Unrecognized RUN_SPEC expression")
    encoded = ast.literal_eval(value.args[0])
    if not isinstance(encoded, str):
        raise ValueError("RUN_SPEC must contain a literal JSON string")
    spec = json.loads(encoded)
    config = _read_json(folder / "config.json")
    context = _read_json(folder / "run-context.json")
    if not isinstance(spec, dict) or set(spec) != {"classification", "seed", "steps", "source_commit", "source_sha256"}:
        raise ValueError("Unrecognized run specification")
    if config != {key: spec[key] for key in ("classification", "seed", "steps")} or spec["classification"] != "synthetic":
        raise ValueError("Prepared configuration does not match the synthetic run specification")
    if context.get("git") != {"commit": spec["source_commit"], "dirty": False}:
        raise ValueError("Prepared run must identify a clean source commit")
    if context.get("seed") != spec["seed"] or context.get("config_sha256") != canonical_json_hash(config):
        raise ValueError("Prepared seed or configuration provenance mismatch")
    if not isinstance(spec["source_commit"], str) or not re.fullmatch(r"[0-9a-f]{40}", spec["source_commit"]):
        raise ValueError("Source revision must be an exact Git commit")
    if manifest["metadata"]["export"]["source_revision"] != spec["source_commit"]:
        raise ValueError("Submission manifest source revision mismatch")
    # prepare_kaggle reads text and writes host line endings; either original
    # newline form is reconstructible without trusting executable source code.
    body = "".join(lines[2:])
    source_hashes = {hashlib.sha256(body.encode()).hexdigest(), hashlib.sha256(body.replace("\n", "\r\n").encode()).hexdigest()}
    if spec["source_sha256"] not in source_hashes:
        raise ValueError("Prepared job body does not match its source SHA-256")
    return spec, manifest


def _list_version_outputs(owner: str, slug: str, version: str) -> dict[str, str]:
    # kaggle 1.8.4's CLI silently drops /version. Its SDK supports this explicit
    # field, so never use `kaggle kernels output` for reproducible collection.
    from kaggle import api
    from kagglesdk.kernels.types.kernels_api_service import ApiListKernelSessionOutputRequest

    selected: dict[str, str] = {}
    seen_tokens: set[str] = set()
    page_token = ""
    with api.build_kaggle_client() as client:
        for _ in range(100):
            request = ApiListKernelSessionOutputRequest()
            request.user_name = owner
            request.kernel_slug = slug
            # The Kaggle API expects the label form ``v1`` even though the
            # public kernel reference is written ``owner/slug/1``.
            request.version_label = f"v{version}"
            request.page_size = 100
            request.page_token = page_token
            response = client.kernels.kernels_api_client.list_kernel_session_output(request)
            for item in response.files or []:
                name = item.file_name
                if name not in EXPECTED_FILES or name in selected:
                    raise ValueError("Kaggle returned an unexpected or duplicate output filename")
                selected[name] = item.url
            page_token = response.next_page_token or ""
            if not page_token:
                break
            if page_token in seen_tokens:
                raise ValueError("Kaggle output pagination repeated a token")
            seen_tokens.add(page_token)
        else:
            raise ValueError("Kaggle output pagination exceeded its limit")
    if set(selected) != EXPECTED_FILES:
        raise ValueError("Numbered Kaggle run does not contain the complete expected output set")
    return selected


def _check_download_url(url: str) -> None:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    allowed = ("kaggleusercontent.com", "kaggle.com", "storage.googleapis.com")
    if (parts.scheme != "https" or not any(host == domain or host.endswith("." + domain) for domain in allowed)
            or parts.username or parts.password or parts.port not in (None, 443)):
        raise ValueError("Kaggle output URL is not an approved HTTPS download host")


def _download_file(url: str, destination: Path, limit: int = MAX_FILE_BYTES) -> None:
    import requests

    # New session has no Kaggle headers/cookies; trust_env=False also disables
    # implicit .netrc credentials. Signed URLs are never persisted or logged.
    with requests.Session() as session:
        session.trust_env = False
        for _ in range(6):
            _check_download_url(url)
            try:
                with session.get(url, stream=True, timeout=(15, 60), allow_redirects=False) as response:
                    if response.status_code in (301, 302, 303, 307, 308):
                        url = urljoin(url, response.headers.get("Location", ""))
                        continue
                    response.raise_for_status()
                    length = response.headers.get("Content-Length")
                    if length and int(length) > limit:
                        raise ValueError("Kaggle output exceeds the smoke-artifact size limit")
                    received = 0
                    with destination.open("xb") as handle:
                        for chunk in response.iter_content(chunk_size=1024 * 1024):
                            if not chunk:
                                continue
                            received += len(chunk)
                            if received > limit:
                                raise ValueError("Kaggle output exceeds the smoke-artifact size limit")
                            handle.write(chunk)
                    return
            except requests.RequestException:
                raise RuntimeError("Kaggle output download failed; signed URL details suppressed") from None
        raise RuntimeError("Kaggle output download exceeded the redirect limit")


def _verify_outputs(folder: Path, expected_spec: dict) -> dict:
    manifest = _read_json(folder / "output-manifest.json")
    if (not isinstance(manifest, dict) or set(manifest) != {"schema_version", "classification", "files"}
            or manifest["schema_version"] != "brain-reporting.kaggle-output.v1"
            or manifest["classification"] != "synthetic" or not isinstance(manifest["files"], list)):
        raise ValueError("Unsupported Kaggle output manifest")
    seen = set()
    for record in manifest["files"]:
        if not isinstance(record, dict) or set(record) != {"path", "sha256", "size_bytes"}:
            raise ValueError("Malformed Kaggle output record")
        name = record["path"]
        if not isinstance(name, str) or name not in PAYLOAD_FILES or name in seen:
            raise ValueError("Unexpected or duplicate output manifest path")
        seen.add(name)
        path = folder / name
        if type(record["size_bytes"]) is not int or record["size_bytes"] != path.stat().st_size or record["sha256"] != sha256_file(path):
            raise ValueError("Downloaded artifact failed size or SHA-256 verification")
    if seen != PAYLOAD_FILES or _read_json(folder / "run-spec.json") != expected_spec:
        raise ValueError("Downloaded run does not match the prepared source and configuration")
    runtime = _read_json(folder / "runtime.json")
    if not runtime.get("gpu") or type(runtime.get("gpu_count")) is not int or runtime["gpu_count"] < 1 or not runtime.get("cuda"):
        raise ValueError("Downloaded runtime does not confirm CUDA execution")
    metrics = _read_json(folder / "metrics.json")
    if metrics.get("clinical_metrics", "missing") is not None or metrics.get("latency_target_measured") is not False:
        raise ValueError("Smoke run must not claim clinical performance")
    return manifest


def collect_kaggle(kernel_version: str, out: Path, submission_folder: Path) -> dict:
    """Download and verify an exact version, producing separate HF export bundles.

    On failure the fresh output directory is retained for inspection, without
    export manifests or a success receipt. Retry using a new output directory.
    """
    match = VERSION_REF.fullmatch(kernel_version)
    if not match:
        raise ValueError("Use an exact numbered Kaggle reference: owner/slug/1")
    owner, slug, version = match.groups()
    expected_spec, submission_manifest = _submitted_spec(Path(submission_folder), f"{owner}/{slug}")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    urls = _list_version_outputs(owner, slug, version)
    for name in sorted(EXPECTED_FILES):
        _download_file(urls[name], out / name, 1024 * 1024 if name.endswith(".json") else MAX_FILE_BYTES)
    output_manifest = _verify_outputs(out, expected_spec)
    source_uri = f"https://www.kaggle.com/code/{owner}/{slug}"
    provenance = {"kernel_version": kernel_version, "source_commit": expected_spec["source_commit"],
                  "source_sha256": expected_spec["source_sha256"], "submitted_job_sha256": sha256_file(Path(submission_folder) / "job.py"),
                  "submission_manifest_sha256": submission_manifest["manifest_sha256"],
                  "output_manifest_sha256": sha256_file(out / "output-manifest.json")}
    common = {"run-spec.json", "runtime.json", "metrics.json", "output-manifest.json"}
    manifests = {}
    for kind, filenames in (("data", common | {"synthetic-volumes.pt"}), ("model", common | {"smoke-checkpoint.pt"})):
        manifest = create_export_manifest(out, sorted(filenames), classification="synthetic",
            source_uri=source_uri, source_revision=version, origin="Synthetic random-volume GPU infrastructure smoke test",
            metadata={"provenance": provenance, "artifact_kind": kind})
        name = f"{kind}-export-manifest.json"
        write_manifest(out / name, manifest)
        manifests[kind] = {"path": name, "manifest_sha256": manifest["manifest_sha256"]}
    receipt = {"schema_version": "brain-reporting.kaggle-collection.v1", "status": "verified",
               "collected_at": datetime.now(timezone.utc).isoformat(), **provenance,
               "version_pinning": "SDK ApiListKernelSessionOutputRequest.version_label",
               "files": output_manifest["files"], "exports": manifests,
               "gpu": _read_json(out / "runtime.json")["gpu"]}
    _write_json(out / "collection-receipt.json", receipt)
    return receipt
