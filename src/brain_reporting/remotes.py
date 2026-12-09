"""Explicit development-only cloud operations. The local demo never imports SDKs."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

from .export_policy import create_export_manifest, verify_export_manifest
from .provenance import (
    canonical_json, capture_run_context, read_manifest,
    sha256_file, write_manifest,
)

REPO_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*/[A-Za-z0-9][A-Za-z0-9_.-]*")


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


def _require_repo_id(repo_id: str) -> None:
    if not REPO_ID.fullmatch(repo_id):
        raise ValueError("Expected a provider namespace/repository identifier")


def prepare_kaggle(repo: Path, out: Path, owner: str, seed: int, steps: int = 5) -> dict:
    kernel_id = f"{owner}/brain-reporting-gpu-smoke"
    _require_repo_id(kernel_id)
    if type(steps) is not int or not 1 <= steps <= 100:
        raise ValueError("Smoke-test steps must be between 1 and 100")
    if type(seed) is not int or not 0 <= seed <= 2**64 - 1:
        raise ValueError("Seed must be an integer between 0 and 2**64 - 1")
    config = {"seed": seed, "steps": steps, "classification": "synthetic"}
    context = capture_run_context(repo, config=config, seed=seed)
    if not context["git"]["commit"] or context["git"]["dirty"] is not False:
        raise ValueError("Commit source changes before preparing a reproducible remote run")
    source = repo / "infra" / "kaggle" / "gpu_smoke.py"
    spec = {**config, "source_commit": context["git"]["commit"], "source_sha256": sha256_file(source)}
    out.mkdir(parents=True, exist_ok=False)
    # JSON is parsed at runtime; configuration is never interpolated as executable code.
    (out / "job.py").write_text(
        "import json\nRUN_SPEC = json.loads(" + repr(json.dumps(spec, sort_keys=True)) + ")\n"
        + source.read_text(encoding="utf-8"), encoding="utf-8",
    )
    metadata = {
        "id": kernel_id, "title": "Brain Reporting GPU Smoke", "code_file": "job.py",
        "language": "python", "kernel_type": "script", "is_private": True,
        "enable_gpu": True, "enable_internet": False, "machine_shape": "NvidiaTeslaT4",
        "dataset_sources": [], "competition_sources": [], "kernel_sources": [], "model_sources": [],
    }
    write_json(out / "kernel-metadata.json", metadata)
    write_json(out / "run-context.json", context)
    write_json(out / "config.json", config)
    manifest = create_export_manifest(
        out, ["job.py", "kernel-metadata.json", "run-context.json", "config.json"],
        classification="synthetic", source_uri="project://brain-reporting/gpu-smoke",
        source_revision=context["git"]["commit"], origin="Generated random tensors; no patient inputs",
    )
    write_manifest(out / "export-manifest.json", manifest)
    return {"kernel_id": kernel_id, "directory": str(out), "manifest_sha256": manifest["manifest_sha256"]}


def submit_kaggle(folder: Path) -> dict:
    if (folder / "submission-receipt.json").exists():
        raise ValueError("Submission already recorded; prepare a new run directory to submit again")
    manifest = read_manifest(folder / "export-manifest.json")
    verify_export_manifest(folder, manifest, "kaggle")
    metadata = json.loads((folder / "kernel-metadata.json").read_text(encoding="utf-8"))
    expected = {"job.py", "kernel-metadata.json", "run-context.json", "config.json"}
    if {f["path"] for f in manifest["files"]} != expected:
        raise ValueError("Kaggle submission must contain the exact prepared smoke job files")
    _require_repo_id(metadata["id"])
    if metadata.get("is_private") is not True or metadata.get("enable_internet") is not False:
        raise ValueError("Development job must be private and have internet disabled")
    if metadata.get("enable_gpu") is not True or metadata.get("code_file") != "job.py":
        raise ValueError("Expected the prepared GPU smoke script")
    for key in ("dataset_sources", "competition_sources", "kernel_sources", "model_sources"):
        if metadata.get(key) != []:
            raise ValueError("Smoke jobs cannot attach external data sources")
    # Stage only verified bytes. An unrelated .env/data file can never be swept up.
    with tempfile.TemporaryDirectory(prefix="brain-kaggle-") as temp:
        stage = Path(temp)
        for record in manifest["files"]:
            content = (folder / record["path"]).read_bytes()
            if hashlib.sha256(content).hexdigest() != record["sha256"]:
                raise ValueError("File changed after manifest verification")
            (stage / record["path"]).write_bytes(content)
        result = subprocess.run(
            ["kaggle", "kernels", "push", "-p", str(stage), "--accelerator", "NvidiaTeslaT4", "--timeout", "600"],
            text=True, capture_output=True, timeout=180, check=True,
        )
    receipt = {
        "kernel_id": metadata["id"], "manifest_sha256": manifest["manifest_sha256"],
        "submission_response": result.stdout.strip(), "status": "submitted_not_verified_complete",
    }
    write_json(folder / "submission-receipt.json", receipt)
    return receipt


def init_huggingface(namespace: str) -> dict:
    from huggingface_hub import HfApi
    api = HfApi()
    account = api.whoami()["name"]
    repositories = []
    for name, kind in (("brain-reporting-dev-data", "dataset"), ("brain-reporting-artifacts", "model")):
        repo_id = f"{namespace}/{name}"
        _require_repo_id(repo_id)
        api.create_repo(repo_id, repo_type=kind, private=True, exist_ok=True)
        info = api.repo_info(repo_id, repo_type=kind)
        if not info.private:
            raise ValueError(f"Existing repository is public: {repo_id}; refusing to upload")
        repositories.append({"repo_id": repo_id, "repo_type": kind, "private": info.private, "revision": info.sha})
    return {"authenticated_account": account, "repositories": repositories}


def publish_huggingface(root: Path, manifest_path: Path, repo_id: str, repo_type: str, receipt: Path) -> dict:
    _require_repo_id(repo_id)
    if repo_type not in {"model", "dataset"}:
        raise ValueError("Only private model or dataset repositories are supported")
    if receipt.exists():
        raise ValueError("Choose a new receipt filename; run records are immutable")
    manifest = read_manifest(manifest_path)
    verify_export_manifest(root, manifest, "huggingface")
    if any(record["path"].casefold() == "export-manifest.json" for record in manifest["files"]):
        raise ValueError("export-manifest.json is reserved for the bundle manifest")
    from huggingface_hub import CommitOperationAdd, HfApi
    api = HfApi()
    info = api.repo_info(repo_id, repo_type=repo_type)
    if not info.private:
        raise ValueError("Hugging Face destination must be private")
    prefix = f"bundles/{manifest['manifest_sha256']}"
    operations = []
    # Use a verified snapshot and exactly selected filenames, never upload_folder(root).
    with tempfile.TemporaryDirectory(prefix="brain-hf-") as temp:
        stage = Path(temp)
        for record in manifest["files"]:
            path = stage / record["path"]
            path.parent.mkdir(parents=True, exist_ok=True)
            content = (root / record["path"]).read_bytes()
            if hashlib.sha256(content).hexdigest() != record["sha256"]:
                raise ValueError("File changed after manifest verification")
            path.write_bytes(content)
            operations.append(CommitOperationAdd(path_in_repo=f"{prefix}/{record['path']}", path_or_fileobj=path))
        operations.append(CommitOperationAdd(path_in_repo=f"{prefix}/export-manifest.json", path_or_fileobj=canonical_json(manifest)))
        commit = api.create_commit(
            repo_id=repo_id, repo_type=repo_type, operations=operations,
            commit_message=f"Store verified development bundle {manifest['manifest_sha256'][:12]}",
            parent_commit=info.sha,
        )
    value = {"repo_id": repo_id, "repo_type": repo_type, "revision": commit.oid,
             "url": commit.commit_url, "path": prefix, "manifest_sha256": manifest["manifest_sha256"]}
    write_json(receipt, value)
    return value
