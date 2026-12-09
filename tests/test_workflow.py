import copy
import json
from pathlib import Path
import tempfile
import unittest

from brain_reporting.workflow import build_draft, render_report, run_demo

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

    def test_malformed_containers_and_items_raise_validation_errors(self):
        for field in ("history", "current_observations"):
            for value in (None, {}, "text", [None], [[]], ["text"]):
                with self.subTest(field=field, value=value):
                    study = copy.deepcopy(self.study)
                    study[field] = value
                    with self.assertRaises(ValueError):
                        build_draft(study, self.template)
        for field, value in (("evidence", [None]), ("evidence", [["uid"]]),
                             ("measurement", []), ("measurement", "6 mm"),
                             ("finding_id", ["unhashable"])):
            with self.subTest(field=field, value=value):
                study = copy.deepcopy(self.study)
                study["current_observations"][0][field] = value
                with self.assertRaises(ValueError):
                    build_draft(study, self.template)

    def test_measurements_require_finite_nonnegative_numbers(self):
        for value in (float("nan"), float("inf"), -float("inf"), -1, True, "6", 10 ** 400):
            with self.subTest(value=value):
                study = copy.deepcopy(self.study)
                study["current_observations"][0]["measurement"]["value"] = value
                with self.assertRaises(ValueError):
                    build_draft(study, self.template)

    def test_clinical_flags_require_actual_booleans(self):
        for field in ("urgent", "negated", "include_in_impression"):
            for value in ("false", "true", 0, 1, None):
                with self.subTest(field=field, value=value):
                    study = copy.deepcopy(self.study)
                    study["current_observations"][0][field] = value
                    with self.assertRaises(ValueError):
                        build_draft(study, self.template)

    def test_template_controls_section_order_without_removing_banners(self):
        self.template["sections"] = ["impression", "current_findings", "history"]
        draft = build_draft(self.study, self.template)
        report = render_report(draft)
        self.assertEqual(draft["template"]["sections"], self.template["sections"])
        self.assertLess(report.index("IMPRESSION (unverified)"), report.index("CURRENT STUDY FINDINGS"))
        self.assertLess(report.index("CURRENT STUDY FINDINGS"), report.index("HISTORICAL INFORMATION"))
        self.assertIn("UNVERIFIED DRAFT - RADIOLOGIST REVIEW REQUIRED", report)
        self.assertIn("POTENTIALLY CRITICAL OBSERVATIONS - REVIEW REQUIRED", report)

    def test_template_sections_require_each_required_section_once(self):
        for sections in (None, "history", [], ["history", "impression"],
                         ["history", "history", "impression"],
                         ["history", "impression", "unknown"],
                         ["history", "impression", {}]):
            with self.subTest(sections=sections):
                template = copy.deepcopy(self.template)
                template["sections"] = sections
                with self.assertRaises(ValueError):
                    build_draft(self.study, template)

    def test_template_approval_cannot_be_a_truthy_string(self):
        self.template["department_approved"] = "false"
        with self.assertRaises(ValueError):
            build_draft(self.study, self.template)


if __name__ == "__main__":
    unittest.main()
