import unittest
from brain_reporting.voice import apply_edit, propose_edit


class VoiceTests(unittest.TestCase):
    def test_clinical_changes_are_visible_and_require_confirmation(self):
        before = "No 6 mm left frontal focus."
        proposal = propose_edit(before, "A 9 mm right temporal focus.")
        self.assertEqual(set(proposal["risk_categories"]),
                         {"numbers", "laterality", "anatomical_terms", "negation"})
        with self.assertRaises(ValueError):
            apply_edit(before, proposal)
        result = apply_edit(before, proposal, confirmed_by="synthetic-reviewer")
        self.assertEqual(result["text"], proposal["after"])
        self.assertFalse(result["release_allowed"])

    def test_unknown_vocabulary_still_requires_confirmation(self):
        proposal = propose_edit("Finding stable.", "Finding progressed.")
        self.assertTrue(proposal["requires_confirmation"])
        with self.assertRaises(ValueError):
            apply_edit(proposal["before"], proposal)

    def test_stale_and_tampered_edit_rejected(self):
        proposal = propose_edit("No focus.", "Focus present.")
        with self.assertRaises(ValueError):
            apply_edit("Different report.", proposal, confirmed_by="reviewer")
        proposal["after"] = "Unexpected new content."
        with self.assertRaises(ValueError):
            apply_edit("No focus.", proposal, confirmed_by="reviewer")

    def test_forged_confirmation_flag_does_not_skip_confirmation(self):
        proposal = propose_edit("No focus.", "Focus present.")
        proposal["requires_confirmation"] = False
        with self.assertRaises(ValueError):
            apply_edit("No focus.", proposal)

    def test_unchanged_text_is_noop(self):
        proposal = propose_edit("No focus.", "No focus.")
        self.assertEqual(apply_edit("No focus.", proposal)["status"], "unchanged")


if __name__ == "__main__":
    unittest.main()
