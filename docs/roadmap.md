# Implementation roadmap

The first milestone is runnable synthetic plumbing and reproducible infrastructure. None of the milestones below implies clinical performance has been established. Hospital licenses, approvals, acceptance criteria and radiologist validation remain under the user's control.

| Milestone | Deliverable | Evidence needed to close it |
| --- | --- | --- |
| 0. Foundation | Local project/CLI, Git history, synthetic draft workflow, manifests, export policy, private development registry and Kaggle job configuration | Tests pass; synthetic run produces traceable outputs; remote resources are verified where credentials permit |
| 1. Dataset and local intake | Fail-closed dataset registry; immutable source manifests; DICOM series inventory and geometry validation; document adapters; explicit patient/study matching | Every source has an access/license receipt and immutable revision; mismatched and ambiguous inputs fail visibly; source document/date and study references survive round trips |
| 2. Image baseline | Separate CT and MRI adapters using locally available, versioned models | Full study input contract, missing-sequence handling, evidence references and per-modality baseline measurements on a frozen split |
| 3. History and drafting | Local text/OCR extraction, evidence-linked history, department template implementation | Source-grounded extraction review, unsupported-statement checks, correct temporal separation and template conformance |
| 4. Voice editing | Local speech recognition, radiology vocabulary and reversible edit proposals | Indian-accented English evaluation; laterality, anatomy, measurement and negation error analysis; meaning-changing edits require confirmation |
| 5. Review workstation | Linked images/history/draft interface, visible alerts, edit audit trail and hospital sign-off integration | Radiologists can inspect evidence, resolve flags and explicitly sign; unsigned drafts cannot enter report distribution |
| 6. Hospital validation | Frozen deployment artifact and independent radiologist evaluation | Separate CT/MRI results, subgroup analysis, failure review and signed institutional acceptance records |

## Immediate next experiments

1. Complete the manual access/license decisions in `configs/datasets.json`; do not enable a source by copying a URL alone.
2. Build patient-level source manifests and freeze leakage-safe CT/MR/text/voice splits before downloading large archives.
3. Freeze the input and output contracts before choosing image and speech models. A single MRI image is not a substitute for a multi-sequence study.
4. Identify the hospital's CT protocol mix, MRI sequences, document formats, templates and target workstation hardware. Keep sample hospital records within that environment.
5. Select baseline models and dataset revisions after the user completes licensing review, then train the staged CT/MR/history/voice tracks separately.
6. Establish a modality-specific benchmark before optimizing latency or replacing the synthetic adapters.

## Decisions still needed

- Which CT protocols and MRI sequences are in the initial clinical scope, including contrast studies, incomplete acquisitions and postoperative cases?
- What event starts the latency timer, and does the proposed ten-second target include transfer, history extraction, cold startup and image preprocessing?
- Which existing viewer, PACS/RIS, identity service and signing workflow should be integrated?
- Is Hindi/Gujarati code-mixing in scope? If so, define expected languages/scripts, speaker mix and annotation rules before claiming support.
- Which department templates and radiologist review rubric define an acceptable draft?

Do not optimize or report the synthetic demo's execution time as clinical inference latency. A GPU smoke test demonstrates provisioning and computation only.
