# Dataset and training plan

The supplied sources are now recorded in [configs/datasets.json](../configs/datasets.json). The registry is deliberately fail-closed: no source is downloadable or trainable until the owner records its exact provider revision, license/access decision, checksum, permitted use, and patient-level split manifest. This is an engineering gate, not a substitute for the owner's licensing, institutional approval or validation work.

## What each source contributes

| Track | Sources | Use in the model program |
| --- | --- | --- |
| CT detection and segmentation | RSNA ICH, CTRG-Brain, INSTANCE 2022, CQ500 | CT encoder and hemorrhage/critical-finding heads; segmentation labels are auxiliary supervision. CQ500 is held out for external evaluation by default. |
| MRI segmentation and stroke | BraTS, ISLES 2022, APIS | MRI encoder and lesion/structure heads; preserve sequence availability and challenge restrictions. |
| MRI image-to-report | MR-RATE, RadGenome-Brain MRI | MRI-to-report alignment and grounded evidence learning. Keep RadGenome masks/evidence linked to the scan. |
| CT image-to-report | CTRG-Brain | CT-to-report alignment after a patient-level split; its external archive and terms must be verified first. |
| Clinical history and report structure | MIMIC-IV-Note, MIMIC-IV, RadGraph, ReportQA | Separate history retrieval, temporal/source grounding, entity-relation supervision and report evaluation. These do not provide brain pixels. |
| Voice editing | IndicVoices, Svarah, PriMock57 | Separate ASR and edit-intent components. Add a radiology vocabulary and a locally collected, approved radiology speech set before claiming radiology voice accuracy. |

This should be a staged multi-task system, not one undifferentiated training run:

1. Build immutable, patient-disjoint manifests and modality/sequence inventories. Reject any source whose access or terms are unresolved.
2. Train CT and MRI image encoders with separate modality heads. Keep CT non-contrast hemorrhage, MRI stroke, and tumour tasks labelled by source and task rather than collapsing labels into one ontology.
3. Train report-alignment adapters on MR-RATE/RadGenome and CTRG only after report provenance and section structure are verified. Use RadGraph and ReportQA for structure/evaluation, not as image training data.
4. Add a local history adapter using MIMIC-derived text only inside the approved environment. Preserve patient/document/date/source links and keep all derived artifacts local.
5. Train and evaluate voice editing separately. Use Svarah and IndicVoices for Indian English/language robustness; PriMock57 is a general medical-speech resource. Build a radiology-specific error set for laterality, numbers, units, anatomy, negation and code-mixing.
6. Combine the adapters behind the existing unverified-draft workflow. Every generated finding must retain current-image evidence or historical source/date evidence. Do not allow an image-to-report model to invent history.
7. Evaluate CT and MRI separately on patient-disjoint frozen splits. Hold out CQ500 and any challenge hidden test data from tuning. Report segmentation, detection, report, grounding, voice and latency metrics using the protocol in [evaluation.md](evaluation.md).

## Current gate

Run the deterministic registry check without downloading anything:

```powershell
python scripts/validate_dataset_registry.py
python -m pytest tests/test_dataset_registry.py
```

The next implementation step is a manifest builder that records source revision, file hashes, patient/study IDs, modality/sequence, license receipt and split membership. It must refuse a training run when any selected dataset has `training_enabled: false` or when patient IDs cannot be recovered for a leakage-safe split.
