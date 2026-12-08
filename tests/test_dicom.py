from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from brain_reporting.dicom import inventory_study


class DicomTests(unittest.TestCase):
    def setUp(self):
        self.header = SimpleNamespace(PatientID="synthetic-patient", StudyInstanceUID="1.2.3",
                                      SeriesInstanceUID="1.2.3.4", SOPInstanceUID="1.2.3.4.5", Modality="CT")

    def inspect(self, header):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "image.dcm").write_bytes(b"synthetic-header-reader-test")
            fake_module = SimpleNamespace(dcmread=lambda *args, **kwargs: header)
            with patch.dict("sys.modules", {"pydicom": fake_module}):
                return inventory_study(directory, expected_patient_id="synthetic-patient", expected_study_uid="1.2.3")

    def test_inventory_never_claims_pixel_analysis(self):
        result = self.inspect(self.header)
        self.assertFalse(result["pixel_analysis_performed"])
        self.assertEqual(result["instance_count"], 1)
        self.assertTrue(result["patient_link_verified"])

    def test_wrong_patient_and_study_rejected(self):
        for attribute in ("PatientID", "StudyInstanceUID"):
            header = SimpleNamespace(**vars(self.header))
            setattr(header, attribute, "wrong")
            with self.assertRaises(ValueError):
                self.inspect(header)

    def test_non_brain_workflow_modality_rejected(self):
        self.header.Modality = "US"
        with self.assertRaises(ValueError):
            self.inspect(self.header)


if __name__ == "__main__":
    unittest.main()
