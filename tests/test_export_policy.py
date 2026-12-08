from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from brain_reporting.export_policy import ExportPolicyError, create_export_manifest, verify_export_manifest
from brain_reporting.provenance import ProvenanceError, canonical_json_hash, create_manifest


class ExportPolicyTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / "fixture.json").write_text('{"synthetic":true}', encoding="utf-8")

    def manifest(self, classification="synthetic", **kwargs):
        arguments = {"classification": classification, "source_uri": "project://brain-reporting/examples",
                     "source_revision": "sha256:1234", "origin": "Generated synthetic fixture"}
        arguments.update(kwargs)
        return create_export_manifest(self.root, ["fixture.json"], **arguments)

    def test_synthetic_files_verified_for_both_destinations(self):
        manifest = self.manifest()
        for destination in ("kaggle", "huggingface"):
            self.assertEqual(verify_export_manifest(self.root, manifest, destination), [self.root / "fixture.json"])

    def test_public_non_patient_class_allowed(self):
        manifest = self.manifest("public_non_patient", source_uri="https://example.org/test-fixture")
        self.assertEqual(len(verify_export_manifest(self.root, manifest, "huggingface")), 1)

    def test_hospital_deidentified_and_unknown_refused(self):
        for classification in ("hospital", "deidentified_hospital", "deidentified", "public_patient", "unknown", "", None):
            with self.subTest(classification=classification), self.assertRaises(ExportPolicyError):
                self.manifest(classification)

    def test_verifier_checks_policy_even_if_manifest_hash_is_resealed(self):
        manifest = self.manifest()
        manifest["metadata"]["export"]["classification"] = "hospital"
        manifest["manifest_sha256"] = canonical_json_hash({key: value for key, value in manifest.items() if key != "manifest_sha256"})
        with self.assertRaises(ExportPolicyError):
            verify_export_manifest(self.root, manifest, "kaggle")

    def test_unclassified_manifest_cannot_export(self):
        manifest = create_manifest(self.root, ["fixture.json"])
        with self.assertRaises(ExportPolicyError):
            verify_export_manifest(self.root, manifest, "kaggle")

    def test_unsupported_destination_rejected(self):
        with self.assertRaises(ExportPolicyError):
            verify_export_manifest(self.root, self.manifest(), "unknown-cloud")

    def test_tampered_export_file_rejected(self):
        manifest = self.manifest()
        (self.root / "fixture.json").write_text("hospital-derived content")
        with self.assertRaises(ProvenanceError):
            verify_export_manifest(self.root, manifest, "huggingface")

    def test_sources_with_secrets_or_local_paths_rejected(self):
        for source in ("file:///C:/hospital/case", "https://user:secret@example.org/data",
                       "https://example.org/data?token=secret", "https://example.org/data#patient", "relative/path"):
            with self.subTest(source=source), self.assertRaises(ExportPolicyError):
                self.manifest(source_uri=source)

    def test_origin_and_revision_required(self):
        for kwargs in ({"origin": ""}, {"source_revision": ""}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ExportPolicyError):
                self.manifest(**kwargs)

    def test_export_metadata_cannot_override_declaration(self):
        with self.assertRaises(ExportPolicyError):
            self.manifest(metadata={"export": {"classification": "hospital"}})


if __name__ == "__main__":
    unittest.main()
