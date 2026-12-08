# Architecture

This project begins as a reproducible development foundation. The synthetic demo exercises data linkage, report assembly, review checks and edit confirmation. It does not interpret CT/MRI pixels, transcribe audio or provide a clinical diagnosis. Read the root README for the current runnable commands.

## Deployment boundaries

| Environment | Purpose | Permitted content |
| --- | --- | --- |
| Local development | Orchestration, configuration, tests, experiment records | Source code and synthetic fixtures; hospital material only on a hospital-approved workstation |
| Git | Versioned code, configuration, template definitions and documentation | No patient records, DICOM studies, credentials or model weights |
| Kaggle | Development GPU jobs and reproducibility experiments | Explicitly selected synthetic or public non-patient inputs |
| Hugging Face | Private development dataset and artifact repositories | Explicitly selected eligible inputs/artifacts with manifests and immutable revisions |
| Hospital environment | DICOM/history intake, model inference, voice capture, review and signing integration | All hospital data, including de-identified hospital data and derived artifacts |

Kaggle and the public Hugging Face service are external cloud services, even when a notebook or repository is private. They are development infrastructure, not part of the hospital inference path. Do not assume that de-identification, a public medical dataset, a checkpoint, an embedding or an evaluation log makes hospital-derived information eligible for export. Hospital-trained artifacts remain inside the approved environment. Manual licensing, institutional approvals and clinical validation are owned by the user.

## Intended hospital workflow

1. Ingest DICOM files and register the study's patient identity, study UID, modality and series inventory. Keep image geometry, ordering and acquisition context. Reject ambiguous linkage; do not infer identity from filenames.
2. Link history records through an explicit patient/study association. Preserve the original document, source, document date and extraction location. Keep extraction uncertainty visible.
3. Run modality-specific image processing and history extraction independently. Attach image evidence to current observations and document evidence to historical context.
4. Assemble findings and impression using a versioned department template. Current observations and history remain distinct, including when they conflict.
5. Present images, source history and the unverified draft together. Potential critical findings create review alerts; they do not become externally released diagnoses.
6. Convert local audio to a proposed edit. Show the before/after text and require confirmation when meaning could change. Retain the original wording and edit provenance.
7. Check patient/study linkage, laterality, measurements, units and negation before sign-off. The radiologist resolves flagged differences and signs in the hospital's authorized workflow.

The initial demo ends at an unverified draft. A clinician identity system, authenticated sign-off, report distribution and PACS/RIS integration are future work. An optional patient summary must be derived from a signed report, clearly labeled and kept separate from it.

## Interfaces and isolation

Keep image inference, document extraction, speech recognition, report generation and consistency checking behind separate adapters. Each adapter must return its version, input references, evidence references, elapsed time and failure state. A missing or failed image model must report that limitation; it must not silently substitute a normal examination.

The hospital deployment must support local model weights and offline dependencies. Export code belongs to the development orchestration path. Environment flags alone are not network isolation: hospital deployment needs infrastructure-enforced egress controls, local storage, access controls, retention rules and an audit destination.

## Reproducibility chain

Every development run should connect:

`Git commit + configuration hash + input file hashes/revisions + environment + seed -> output hashes + metrics + remote artifact revision`

Record the runtime dependency inventory, accelerator, driver/runtime versions, preprocessing version, model revision and deterministic settings. Reject modified inputs when their hashes differ from the manifest. Preserve failed runs and the reason for failure. A recorded seed is not a guarantee of identical results across GPU architectures; report measured reproducibility limits.

Dataset partitions are immutable, patient-disjoint and versioned. Export bundles contain an explicit list of eligible files, never an entire working directory. Upload receipts identify the exact remote commit or dataset version rather than only a moving branch name.
