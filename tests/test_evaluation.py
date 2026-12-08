import unittest
from brain_reporting.evaluation import evaluate_cases


class EvaluationTests(unittest.TestCase):
    def test_modalities_and_stages_are_not_pooled(self):
        result = evaluate_cases([
            {"modality": "CT", "image": {"reference_labels": ["a", "b"], "predicted_labels": ["a", "c"]},
             "history": {"reference_facts": ["headache"], "predicted_facts": []},
             "draft": {"reference": "No focus", "prediction": "A focus"},
             "voice": {"reference": "No 6 mm left frontal focus", "prediction": "A 9 mm right temporal focus"},
             "latency_seconds": 12},
            {"modality": "MR", "image": {"reference_labels": ["a"], "predicted_labels": ["a"]},
             "latency_seconds": 5},
        ])["modalities"]
        self.assertEqual(result["CT"]["image_analysis"]["f1"], .5)
        self.assertEqual(result["MR"]["image_analysis"]["f1"], 1.)
        self.assertEqual(result["CT"]["history_extraction"]["recall"], 0.)
        self.assertEqual(result["CT"]["draft_lexical_agreement"]["word_error_rate"], .5)
        self.assertEqual(result["CT"]["latency"]["under_target_rate"], 0.)
        self.assertEqual(result["MR"]["latency"]["under_target_rate"], 1.)
        for metric in result["CT"]["voice"]["categories"].values():
            self.assertEqual(metric["sequence_error_rate"], 1.)

    def test_missing_results_are_null_not_invented_accuracy(self):
        result = evaluate_cases([])["modalities"]
        self.assertIsNone(result["CT"]["image_analysis"]["precision"])
        self.assertIsNone(result["MR"]["voice"]["word_error_rate"])
        self.assertEqual(result["CT"]["case_count"], 0)

    def test_invalid_measurement_rejected(self):
        for value in (-1, float("nan"), float("inf"), True):
            with self.assertRaises(ValueError):
                evaluate_cases([{"modality": "CT", "latency_seconds": value}])
        with self.assertRaises(ValueError):
            evaluate_cases([{"modality": "MRI"}])


if __name__ == "__main__":
    unittest.main()
