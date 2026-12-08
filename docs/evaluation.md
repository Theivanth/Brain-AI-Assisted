# Evaluation protocol

This is a protocol for future measurement, not a validation report. Synthetic unit tests establish software behavior only. No CT/MRI diagnostic, speech-recognition or ten-second performance claim is established by this repository's initial scaffold.

## Initial metric implementation

The initial evaluator groups labeled cases by `modality` (`CT` or `MR`). Image labels and history facts use exact-match precision/recall/F1. Draft text uses exact match and token edit distance; voice text adds counts for laterality, numbers, anatomical terms and negation. These are limited software baselines. They do not implement the full clinical evaluation below, measure speech recognition from audio or replace radiologist adjudication. Category vocabularies are incomplete and cannot establish semantic correctness.

## Cohorts and reference labels

Maintain separate CT and MRI result tables. Split by patient, including all studies, repeat visits, documents and voice samples from that patient in one partition. Where appropriate, add a held-out hospital/time period. Freeze split membership and hash it before training or tuning; do not use the final test set to choose thresholds or prompts.

Document inclusion/exclusion rules, missing data, case counts and prevalence. Stratify CT by protocol, contrast, slice thickness, scanner and artifact burden. Stratify MRI by sequence availability, acquisition parameters, scanner, artifacts and contrast. Record incomplete studies and failed ingestion in the denominator rather than silently dropping them.

Radiologists annotate findings, laterality, location, size/units, uncertainty and urgency, with image or document evidence. Define independent reading and adjudication rules. Assess inter-reader disagreement and keep annotations separate from model outputs. The user runs institutional validation on de-identified hospital material inside the approved environment.

## Required result groups

| Component | Report separately for CT and MRI |
| --- | --- |
| Image analysis | Per-finding sensitivity/specificity and precision with denominators; clinically relevant localization/segmentation metrics where applicable; false negatives, false positives, unsupported findings and failures |
| History extraction | Patient/study association error count; relevant fact precision/recall; source/date accuracy; unsupported or temporally misattributed facts; missing-history handling |
| Draft quality | Radiologist correction burden, unsupported statements, omissions, wrong laterality/site/measurement/negation, findings–impression consistency, template completeness and acceptance rubric |
| Voice editing | Word error rate plus separate errors in laterality, numbers/units, anatomical terms and negation; command intent and target accuracy; erroneous edit application and confirmation bypass rates |
| Review alerts | Potential critical finding recall, false alerts per study, alert latency and disposition; consistency checker sensitivity and false alarms |
| Workflow | Time to first draft, time to reviewed report, edits per report, failed/aborted studies, concurrency and resource use |

For each count-based rate, retain numerator and denominator and report uncertainty intervals. Show macro and micro summaries only alongside per-finding results. A zero denominator is unavailable, not zero error. Keep an error ledger linking each counted error to a reviewed case and frozen output version.

Voice evaluation includes Indian-accented English, multiple speakers, clinical vocabulary, microphones and realistic background noise. If Hindi/Gujarati is included later, report each language/code-mixing subgroup separately. Text-only edit tests do not measure audio transcription accuracy. Report numbers and negation independently even if overall word error rate is low.

## Latency definition

The proposed target is under ten seconds and remains unvalidated. Agree on the start/end events with the department before acceptance testing. At minimum, record both full-study availability-to-visible-draft time and upstream transfer/history acquisition time.

Measure image loading/preprocessing, image inference, document extraction, retrieval, draft generation and consistency checking separately, plus the complete elapsed time. Report cold and warm runs, p50/p95/p99, study size, modality/sequence mix, concurrency, queue time, hardware and model revisions. Include timeouts and failures. Cache status must be explicit; precomputed findings are not an image inference benchmark.

## Release evidence

Preserve each evaluation's code commit, dataset/split hashes, model revisions, template version, configuration, seed, environment inventory, predictions, adjudicated labels and metric implementation version. Hospital predictions and labels remain local. Use aggregate non-patient synthetic development metrics for external infrastructure checks.

Before a hospital release, rerun the agreed regression set against the exact deployable artifact and have radiologists review clinically meaningful failures. Manual approval and acceptance records are maintained by the user; automated tests do not substitute for them.
