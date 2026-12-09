"""Provider calls are mocked: tests never contact Kaggle or Hugging Face."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from brain_reporting import remotes
from brain_reporting.export_policy import create_export_manifest
from brain_reporting.provenance import ProvenanceError, read_manifest, write_manifest


COMMIT = "a" * 40
REMOTE_COMMIT = "b" * 40
PREPARED_FILES = {"job.py", "kernel-metadata.json", "run-context.json", "config.json"}


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    repo = tmp_path / "repository"
    source = repo / "infra" / "kaggle" / "gpu_smoke.py"
    source.parent.mkdir(parents=True)
    source.write_text("print('synthetic smoke')\n", encoding="utf-8")
    monkeypatch.setattr(remotes, "capture_run_context", lambda *a, **k: {
        "git": {"commit": COMMIT, "dirty": False}, "seed": k["seed"],
    })
    out = tmp_path / "prepared"
    remotes.prepare_kaggle(repo, out, "test-user", seed=42)
    return repo, out


def reseal(folder, names=PREPARED_FILES):
    manifest = create_export_manifest(
        folder, sorted(names), classification="synthetic",
        source_uri="project://brain-reporting/test", source_revision=COMMIT,
        origin="Synthetic test fixture",
    )
    # Test fixture mutation intentionally replaces its own earlier manifest.
    (folder / "export-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return manifest


def test_prepare_contains_private_offline_gpu_without_external_sources(prepared):
    _, folder = prepared
    metadata = json.loads((folder / "kernel-metadata.json").read_text())
    assert metadata["id"] == "test-user/brain-reporting-gpu-smoke"
    assert metadata["is_private"] is True
    assert metadata["enable_internet"] is False
    assert metadata["enable_gpu"] is True
    assert metadata["machine_shape"] == "NvidiaTeslaT4"
    assert all(metadata[key] == [] for key in (
        "dataset_sources", "competition_sources", "kernel_sources", "model_sources",
    ))
    manifest = read_manifest(folder / "export-manifest.json")
    assert {item["path"] for item in manifest["files"]} == PREPARED_FILES
    assert manifest["metadata"]["export"]["source_revision"] == COMMIT
    namespace = {}
    exec(compile((folder / "job.py").read_text(), "job.py", "exec"), namespace)
    assert namespace["RUN_SPEC"]["source_commit"] == COMMIT
    assert namespace["RUN_SPEC"]["seed"] == 42


@pytest.mark.parametrize("git", [
    {"commit": None, "dirty": False},
    {"commit": COMMIT, "dirty": True},
    {"commit": COMMIT, "dirty": None},
])
def test_prepare_requires_known_clean_committed_source(tmp_path, monkeypatch, git):
    monkeypatch.setattr(remotes, "capture_run_context", lambda *a, **k: {"git": git})
    with pytest.raises(ValueError, match="Commit source"):
        remotes.prepare_kaggle(tmp_path, tmp_path / "out", "test-user", 42)
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("steps", [0, 101, 1.5, True])
def test_prepare_rejects_invalid_step_budget(tmp_path, steps):
    with pytest.raises(ValueError, match="steps"):
        remotes.prepare_kaggle(tmp_path, tmp_path / "out", "test-user", 42, steps)


@pytest.mark.parametrize("seed", [-1, 2**64, 1.5, True])
def test_prepare_rejects_unsupported_seed(tmp_path, seed):
    with pytest.raises(ValueError, match="Seed"):
        remotes.prepare_kaggle(tmp_path, tmp_path / "out", "test-user", seed)


def test_kaggle_stages_only_manifest_files_and_retains_receipt(prepared, monkeypatch):
    _, folder = prepared
    (folder / ".env").write_text("DO_NOT_UPLOAD=secret", encoding="utf-8")
    (folder / "patient-record.txt").write_text("unrelated", encoding="utf-8")
    captured = {}

    def push(args, **kwargs):
        stage = Path(args[args.index("-p") + 1])
        captured["files"] = {p.name: p.read_bytes() for p in stage.iterdir()}
        assert kwargs["check"] is True
        assert args[-2:] == ["--timeout", "600"]
        return SimpleNamespace(stdout="Kernel version 1 successfully pushed")

    monkeypatch.setattr(remotes.subprocess, "run", push)
    result = remotes.submit_kaggle(folder)
    assert set(captured["files"]) == PREPARED_FILES
    assert result["status"] == "submitted_not_verified_complete"
    assert json.loads((folder / "submission-receipt.json").read_text()) == result


def test_kaggle_does_not_repeat_recorded_submission(prepared, monkeypatch):
    _, folder = prepared
    (folder / "submission-receipt.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(remotes.subprocess, "run", lambda *a, **k: pytest.fail("Duplicate remote submission"))
    with pytest.raises(ValueError, match="already recorded"):
        remotes.submit_kaggle(folder)


@pytest.mark.parametrize("field,value", [
    ("is_private", False), ("enable_internet", True), ("enable_gpu", False),
    ("code_file", "other.py"), ("dataset_sources", ["owner/data"]),
    ("competition_sources", ["challenge"]), ("kernel_sources", ["owner/kernel"]),
    ("model_sources", ["owner/model"]),
])
def test_kaggle_rejects_unsafe_metadata_even_with_valid_hashes(prepared, monkeypatch, field, value):
    _, folder = prepared
    path = folder / "kernel-metadata.json"
    metadata = json.loads(path.read_text())
    metadata[field] = value
    path.write_text(json.dumps(metadata), encoding="utf-8")
    reseal(folder)
    monkeypatch.setattr(remotes.subprocess, "run", lambda *a, **k: pytest.fail("Unsafe remote submission"))
    with pytest.raises(ValueError):
        remotes.submit_kaggle(folder)


def test_kaggle_rejects_changed_script(prepared, monkeypatch):
    _, folder = prepared
    (folder / "job.py").write_text("altered", encoding="utf-8")
    monkeypatch.setattr(remotes.subprocess, "run", lambda *a, **k: pytest.fail("Tampered upload"))
    with pytest.raises(ProvenanceError):
        remotes.submit_kaggle(folder)


@pytest.fixture
def hf_bundle(tmp_path):
    root = tmp_path / "bundle"
    root.mkdir()
    (root / "selected.json").write_text('{"synthetic": true}', encoding="utf-8")
    (root / "excluded.txt").write_text("unselected", encoding="utf-8")
    manifest = create_export_manifest(
        root, ["selected.json"], classification="synthetic",
        source_uri="project://brain-reporting/test", source_revision=COMMIT,
        origin="Synthetic test fixture",
    )
    path = tmp_path / "export-manifest.json"
    write_manifest(path, manifest)
    return root, path, manifest


def install_hf_fake(monkeypatch, *, private=True):
    calls = []

    class Operation:
        def __init__(self, path_in_repo, path_or_fileobj):
            self.path_in_repo = path_in_repo
            self.path_or_fileobj = path_or_fileobj

    class Api:
        def repo_info(self, repo_id, repo_type):
            calls.append(("info", repo_id, repo_type))
            return SimpleNamespace(private=private, sha=COMMIT)

        def create_commit(self, **kwargs):
            operations = kwargs["operations"]
            captured = {}
            for operation in operations:
                source = operation.path_or_fileobj
                captured[operation.path_in_repo] = source if isinstance(source, bytes) else Path(source).read_bytes()
            calls.append(("commit", kwargs, captured))
            return SimpleNamespace(oid=REMOTE_COMMIT, commit_url="https://huggingface.co/owner/repo/commit/" + REMOTE_COMMIT)

    monkeypatch.setitem(sys.modules, "huggingface_hub", SimpleNamespace(HfApi=Api, CommitOperationAdd=Operation))
    return calls


def test_hf_uploads_selected_bytes_and_records_immutable_revision(hf_bundle, tmp_path, monkeypatch):
    root, path, manifest = hf_bundle
    calls = install_hf_fake(monkeypatch)
    receipt = tmp_path / "receipts" / "upload.json"
    result = remotes.publish_huggingface(root, path, "owner/repo", "dataset", receipt)
    prefix = "bundles/" + manifest["manifest_sha256"]
    _, args, files = calls[-1]
    assert set(files) == {prefix + "/selected.json", prefix + "/export-manifest.json"}
    assert files[prefix + "/selected.json"] == (root / "selected.json").read_bytes()
    assert json.loads(files[prefix + "/export-manifest.json"]) == manifest
    assert args["parent_commit"] == COMMIT
    assert result["revision"] == REMOTE_COMMIT
    assert result["manifest_sha256"] == manifest["manifest_sha256"]
    assert json.loads(receipt.read_text()) == result


def test_hf_rejects_public_destination_before_upload(hf_bundle, tmp_path, monkeypatch):
    root, path, _ = hf_bundle
    calls = install_hf_fake(monkeypatch, private=False)
    with pytest.raises(ValueError, match="private"):
        remotes.publish_huggingface(root, path, "owner/repo", "dataset", tmp_path / "receipt.json")
    assert [call[0] for call in calls] == ["info"]


def test_hf_rejects_tampered_inputs_before_provider_call(hf_bundle, tmp_path, monkeypatch):
    root, path, _ = hf_bundle
    (root / "selected.json").write_text("changed", encoding="utf-8")
    calls = install_hf_fake(monkeypatch)
    with pytest.raises(ProvenanceError):
        remotes.publish_huggingface(root, path, "owner/repo", "dataset", tmp_path / "receipt.json")
    assert calls == []


def test_hf_does_not_overwrite_existing_receipt(hf_bundle, tmp_path, monkeypatch):
    root, path, _ = hf_bundle
    receipt = tmp_path / "receipt.json"
    receipt.write_text("original receipt", encoding="utf-8")
    calls = install_hf_fake(monkeypatch)
    with pytest.raises(ValueError, match="immutable"):
        remotes.publish_huggingface(root, path, "owner/repo", "dataset", receipt)
    assert calls == []
    assert receipt.read_text() == "original receipt"


def test_hf_rejects_reserved_manifest_filename_before_provider_call(tmp_path, monkeypatch):
    root = tmp_path / "bundle"
    root.mkdir()
    (root / "export-manifest.json").write_text("{}", encoding="utf-8")
    manifest = create_export_manifest(
        root, ["export-manifest.json"], classification="synthetic",
        source_uri="project://brain-reporting/test", source_revision=COMMIT,
        origin="Synthetic test fixture",
    )
    path = tmp_path / "manifest.json"
    write_manifest(path, manifest)
    calls = install_hf_fake(monkeypatch)
    with pytest.raises(ValueError, match="reserved"):
        remotes.publish_huggingface(root, path, "owner/repo", "dataset", tmp_path / "receipt.json")
    assert calls == []
