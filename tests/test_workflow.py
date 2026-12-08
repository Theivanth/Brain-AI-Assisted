import copy
import json
from pathlib import Path
import tempfile
import unittest

from brain_reporting.workflow import build_draft, run_demo

ROOT = Path(__file__).resolve().parents[1]


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.study = json.loads((ROOT / "examples/synthetic_study.json").read_text())
        self.template = json.loads((ROOT / "configs/templates/brain_ct.json").read_text())

    def test_demo_is_unverified_and_history_stays_separate(self):
        with tempfile.TemporaryDirectory() as directory:
            result = run_demo(ROOT / "examples/synthetic_study.json", directory)
            self.assertEqual(result["status"], "unverified_draft")
            self.assertFalse(result["release_allowed"])
            self.assertEqual(result["history"][0]["source"], "synthetic://referral-001")
            self.assertEqual(result["history"][0]["date"], "2026-12-07")
            self.assertNotIn("headache", result["current_findings"][0]["text"])
            self.assertEqual(result["alerts"][0]["status"], "unverified")
            self.assertTrue((Path(directory) / "report.txt").is_file())

    def test_rejects_wrong_patient_and_study_links(self):
        for key in ("patient_id", "target_study_id"):
            study = copy.deepcopy(self.study)
            study["history"][0][key] = "WRONG"
            with self.assertRaises(ValueError):
                build_draft(study, self.template)
        self.study["current_observations"][0]["study_id"] = "WRONG"
        with self.assertRaises(ValueError):
            build_draft(self.study, self.template)

    def test_rejects_missing_source_date_and_evidence(self):
        for field in ("source", "date"):
            study = copy.deepcopy(self.study)
            del study["history"][0][field]
            with self.assertRaises(ValueError):
                build_draft(study, self.template)
        self.study["current_observations"][0]["evidence"] = []
        with self.assertRaises(ValueError):
            build_draft(self.study, self.template)

    def test_conflicting_current_facts_require_review(self):
        duplicate = copy.deepcopy(self.study["current_observations"][0])
        duplicate.update(id="observation-002", laterality="right", negated=True,
                         measurement={"value": 7, "unit": "mm"})
        self.study["current_observations"].append(duplicate)
        flags = build_draft(self.study, self.template)["consistency_flags"]
        self.assertEqual({item["code"] for item in flags},
                         {"laterality_mismatch", "measurement_conflict", "negation_conflict"})

    def test_equivalent_units_do_not_conflict(self):
        duplicate = copy.deepcopy(self.study["current_observations"][0])
        duplicate.update(id="observation-002", measurement={"value": .6, "unit": "cm"})
        self.study["current_observations"].append(duplicate)
        self.assertEqual(build_draft(self.study, self.template)["consistency_flags"], [])

    def test_mri_uses_separate_template(self):
        self.study["modality"] = "MR"
        with self.assertRaises(ValueError):
            build_draft(self.study, self.template)
        template = json.loads((ROOT / "configs/templates/brain_mr.json").read_text())
        self.assertEqual(build_draft(self.study, template)["modality"], "MR")

    def test_demo_rejects_non_synthetic_input(self):
        self.study["synthetic"] = False
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.json"
            path.write_text(json.dumps(self.study))
            with self.assertRaises(ValueError):
                run_demo(path, Path(directory) / "output")


if __name__ == "__main__":
    unittest.main()
