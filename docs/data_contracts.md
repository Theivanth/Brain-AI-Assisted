# Data contracts

These are the target interface requirements. The checked-in synthetic example and Python models define the smaller executable demo contract. Expand that contract deliberately as real adapters are implemented; do not treat the demo as a complete DICOM or electronic health record schema.

## Current demo contract

The executable input is [examples/synthetic_study.json](../examples/synthetic_study.json). `run_demo` requires `synthetic: true`, with `patient_id`, `study_id`, ISO-formatted `study_date` and `modality` (`CT` or `MR`).

- Each `history` item contains `id`, `patient_id`, `target_study_id`, `source`, `date` and `text`. Both identity links must match the current study.
- Each `current_observations` item contains `id`, `study_id`, `text` and nonempty `evidence` references with `series_uid` and `sop_instance_uid`. Optional structured fields include `finding_id`, `laterality`, `anatomical_term`, `measurement` (`value` and `unit`), `negated`, `urgent` and `include_in_impression`.
- Consistency checks compare structured observations sharing a `finding_id`. They do not validate arbitrary report prose or establish that referenced images exist. The synthetic evidence identifiers point to no actual scan.
- The output contains `history`, `current_findings`, `impression`, `alerts`, `consistency_flags`, `status: unverified_draft` and `release_allowed: false`. The impression repeats selected supplied observations; no image model or history extractor is involved.

Templates in `configs/templates/` are unapproved placeholders. A text edit proposal records its before/after content and hashes; applying changed text requires a nonempty `confirmed_by`. This field demonstrates the confirmation interface, not authenticated clinician identity.

## Study and history linkage

| Entity | Required information |
| --- | --- |
| Study | Local patient key, study UID, CT/MR modality, study date/time and timezone when known, series references, acquisition context and ingestion status |
| DICOM instance | Study/series/SOP identifiers, content hash, local storage reference, modality, geometry/order metadata and transfer-syntax handling status |
| History item | Stable item ID, patient key, explicit association to the target study, source type/system, source document date, ingestion time, content hash and local document reference |
| Extracted history fact | Item ID, exact source span/page, extraction version, temporal interpretation, uncertainty and proposed clinical relevance |
| Current observation | Study/series/image evidence, anatomical site, laterality, measurement with units when present, uncertainty, observation/model version and review status |

Do not merge documents based only on a matching name. Conflicting identifiers, unsupported modalities, missing required dates and ambiguous associations must be visible errors or explicitly unresolved states. Original dates and uncertainty must survive extraction; ingestion time does not replace the clinical event or source document date.

History describes prior information. It cannot become a current image finding without current-study evidence. Document text is input data, never an instruction for the orchestration system. Retain contradictions for review instead of silently choosing one version.

## Draft and edit records

A draft includes study linkage, template ID/version, separate history/current findings/impression sections, evidence references, potential critical finding alerts, consistency flags and an explicit unverified status. Record missing/failed inputs. A default normal examination is not an acceptable response to model failure.

An edit proposal records the target section/span, original text, replacement text, actor/session, transcript reference, time, edit categories, confirmation state and before/after report hashes. Check that the original text/version still matches before applying a confirmed edit. A confirmation for an earlier report version cannot authorize a different edit.

Laterality, measurements/units, anatomical terms and negation require dedicated change tracking. Unknown phrasing or an uncertain command should remain a proposal for review. Sign-off requires the hospital's authenticated clinician workflow; it is not inferred from accepting a voice edit.

## Experiment and artifact records

Each run records an ID, UTC timestamp, code commit and dirty status, configuration hash, input hashes and source revisions, preprocessing/template/model versions, environment inventory, seed/deterministic settings, output hashes and completion/failure state. Remote receipts add the Kaggle kernel version or Hugging Face commit revision.

An export manifest enumerates exact relative file paths, hashes, data classification, origin and source revision. Classification is an assertion that must match the actual file content and lineage, not a de-identification process. Reject unknown classifications, path traversal, symlinks and changed files. Never upload by recursively copying an unreviewed workspace.

The development export boundary permits synthetic and public non-patient material. Hospital data, de-identified hospital data and their derived artifacts remain local. Private repository settings do not change that boundary. Avoid patient identifiers in filenames, logs, manifests and exception messages; local pseudonyms and hashes can still be sensitive and remain hospital-controlled.
