from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from brain_reporting.provenance import (
    ProvenanceError, canonical_json_hash, capture_run_context, create_manifest,
    read_manifest, safe_relative_path, sha256_file, verify_manifest, write_manifest,
)


class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / "artifact.txt").write_text("synthetic fixture", encoding="utf-8")

    def test_roundtrip_and_exact_selection(self):
        (self.root / "unselected.txt").write_text("never selected")
        manifest = create_manifest(self.root, ["artifact.txt"], metadata={"seed": 17})
        target = self.root / "manifest.json"
        write_manifest(target, manifest)
        loaded = read_manifest(target)
        self.assertEqual(verify_manifest(self.root, loaded), [self.root / "artifact.txt"])
        self.assertEqual(loaded["files"][0]["sha256"], hashlib.sha256(b"synthetic fixture").hexdigest())
        self.assertNotIn(str(self.root), json.dumps(loaded))

    def test_file_tamper_detected_even_same_size(self):
        manifest = create_manifest(self.root, ["artifact.txt"])
        (self.root / "artifact.txt").write_text("synthetic fixturX", encoding="utf-8")
        with self.assertRaises(ProvenanceError):
            verify_manifest(self.root, manifest)

    def test_metadata_tamper_detected(self):
        manifest = create_manifest(self.root, ["artifact.txt"], metadata={"seed": 17})
        manifest["metadata"]["seed"] = 18
        with self.assertRaises(ProvenanceError):
            verify_manifest(self.root, manifest)

    def test_immutable_write(self):
        manifest = create_manifest(self.root, ["artifact.txt"])
        target = self.root / "manifest.json"
        write_manifest(target, manifest)
        with self.assertRaises(FileExistsError):
            write_manifest(target, manifest)

    def test_paths_reject_traversal_absolute_wildcards_devices_and_ads(self):
        for path in ["../artifact.txt", "/artifact.txt", "a/../artifact.txt", "./artifact.txt",
                     "C:/artifact.txt", "a\\artifact.txt", "*.txt", "artifact.txt:secret",
                     "CON", "NUL.txt", "a//b.txt", "artifact.txt."]:
            with self.subTest(path=path), self.assertRaises(ProvenanceError):
                safe_relative_path(self.root, path)

    def test_directory_not_a_file(self):
        (self.root / "directory").mkdir()
        with self.assertRaises(ProvenanceError):
            create_manifest(self.root, ["directory"])

    def test_duplicate_paths_and_empty_selection_rejected(self):
        for files in ([], ["artifact.txt", "artifact.txt"]):
            with self.subTest(files=files), self.assertRaises(ProvenanceError):
                create_manifest(self.root, files)

    def test_symlink_rejected(self):
        link = self.root / "linked.txt"
        try:
            link.symlink_to(self.root / "artifact.txt")
        except OSError as exc:
            self.skipTest(f"Platform does not permit unprivileged symlinks: {exc}")
        with self.assertRaises(ProvenanceError):
            create_manifest(self.root, ["linked.txt"])
        with self.assertRaises(ProvenanceError):
            sha256_file(link)

    def test_nested_metadata_is_copied(self):
        metadata = {"model": {"revision": "abc"}}
        manifest = create_manifest(self.root, ["artifact.txt"], metadata=metadata)
        metadata["model"]["revision"] = "def"
        verify_manifest(self.root, manifest)
        self.assertEqual(manifest["metadata"]["model"]["revision"], "abc")

    def test_canonical_hash_is_key_order_independent(self):
        self.assertEqual(canonical_json_hash({"b": 1, "a": 2}), canonical_json_hash({"a": 2, "b": 1}))
        with self.assertRaises(ValueError):
            canonical_json_hash({"metric": float("nan")})

    def test_context_has_seed_config_digest_no_secret_or_absolute_path(self):
        context = capture_run_context(self.root, config={"api_token": "not-a-real-secret", "batch_size": 2}, seed=17)
        self.assertEqual(context["seed"], 17)
        self.assertEqual(context["git"], {"commit": None, "dirty": None})
        self.assertEqual(context["config_sha256"], canonical_json_hash({"api_token": "not-a-real-secret", "batch_size": 2}))
        self.assertNotIn("not-a-real-secret", json.dumps(context))
        self.assertNotIn(str(self.root), json.dumps(context))
        self.assertIsInstance(context["packages"], list)

    def test_invalid_seed_rejected(self):
        with self.assertRaises(ProvenanceError):
            capture_run_context(self.root, config={}, seed=True)


if __name__ == "__main__":
    unittest.main()
