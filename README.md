# Brain AI Assisted Reporting

Local-first research foundation for brain CT/MRI report assistance. Hospital images, history, audio, drafts and derived data stay inside the hospital-approved environment. Kaggle and Hugging Face form a separate development path for synthetic or explicitly classified public non-patient material.

**Current milestone:** executable synthetic workflow and reproducible development infrastructure. This is not a trained diagnostic system. Pixel inference, document extraction, speech recognition, the review viewer and authenticated clinical sign-off remain to be implemented. Licensing, institutional approvals and radiologist validation are managed by the project owner.

## Layout

```text
configs/                 Development/on-prem profiles and CT/MR template placeholders
src/brain_reporting/     Local CLI, study contracts, report assembly, edit checks
                        DICOM inventory, evaluation, provenance and remote adapters
examples/                Explicitly synthetic input fixtures
tests/                   Linkage, edit, provenance and export-boundary tests
infra/kaggle/            Synthetic CUDA training/checkpoint smoke job
scripts/                 Checkout runner and environment capture
docs/                    Architecture, data contracts, evaluation and roadmap
requirements/            Dependency/replay guidance
data/                    Local inputs; Git-ignored
models/                  Local approved model snapshots; Git-ignored
artifacts/               Local outputs; Git-ignored
runs/                    Run records, staged jobs and receipts; Git-ignored
.env                     Local credentials; Git-ignored
```

## Run locally

Python 3.11+; the demo has no third-party dependencies and performs no network calls. Run commands from this repository root with source changes committed so the run identifies reproducible code.

```powershell
python scripts/brain.py demo --out runs/demo-001
python scripts/brain.py verify --root runs/demo-001 --manifest runs/demo-001/manifest.json
python -m pytest
```

The demo snapshots its exact input and templates, creates `draft.json` and `report.txt`, and records checksums, Git commit/dirty state, seed, configuration hash and installed package versions. Its supplied observations are synthetic. Critical flags are supplied test inputs, not model detections. A demo timer is not a clinical latency benchmark.

For a project environment:

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev,dicom,remote]"
.venv\Scripts\python scripts/lock_environment.py runs/environment-001.json
```

Direct optional dependencies are pinned in `pyproject.toml`; see [environment limitations](requirements/README.md). The core has also been exercised on the available Python 3.14 environment. No image or language model is downloaded automatically.

## Credentials and source control

The local `.env` accepts `KAGGLE_API_TOKEN` and `HF_TOKEN` (plus legacy Kaggle username/key). Fill values locally. Commands load only these keys, never execute shell expressions, and do not override existing process variables. Plain `kaggle` and `hf` commands do not read this project file automatically. Alternatively use each provider's local login command. Never commit credentials.

Source repository: [Theivanth/Brain-AI-Assisted](https://github.com/Theivanth/Brain-AI-Assisted). Git contains code, configuration, tests and synthetic fixtures; it excludes patient files and generated weights. Commit changes before preparing a Kaggle run; preparation refuses a dirty source tree.

## Kaggle development GPU

```powershell
python scripts/brain.py kaggle-prepare --owner YOUR_KAGGLE_USERNAME --out runs/kaggle-001
python scripts/brain.py kaggle-submit --folder runs/kaggle-001
python scripts/brain.py kaggle-status YOUR_KAGGLE_USERNAME/brain-reporting-gpu-smoke
```

Preparation creates a private GPU job with internet disabled, no attached datasets and an exact-file export manifest. Submission verifies all hashes and stages only those files. The job requests T4 GPUs and fails if CUDA is unavailable. It trains a tiny network on generated random tensors and saves a checkpoint, synthetic tensors, loss trace, seed, source commit, runtime inventory and output checksums. This tests GPU infrastructure only; it reports no CT/MRI clinical accuracy. Quota, GPU availability and provider authentication determine whether Kaggle runs the job.

Retain the Kaggle kernel version reported by submission. Download that exact version's outputs, verify `output-manifest.json`, and preserve both the submission and download receipts before publishing selected files. The documented [Kaggle kernel interface](https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels.md) describes push, status and output operations; available accelerator access is account-dependent.

For the completed smoke run, collect the numbered version through the SDK-backed verifier (the installed CLI can silently ignore a version suffix):

```powershell
python scripts/brain.py kaggle-collect --kernel-version theivanth/brain-reporting-gpu-smoke/1 --out runs/kaggle-001-collected --submission-folder runs/kaggle-001
```

The collector accepts only the exact six expected files, verifies the output manifest, source/config/seed lineage, CUDA runtime and synthetic-only metrics, and writes separate data/model export manifests. It never deserializes checkpoint files.

### Completed training run (synthetic only)

The available development dataset has been trained once by the private Kaggle GPU job. This is an infrastructure smoke model, not a brain CT/MRI model:

- Kernel/version: `theivanth/brain-reporting-gpu-smoke/1`
- Runtime: Tesla T4, deterministic CUDA settings, five optimization steps
- Input: `runs/kaggle-001-collected/synthetic-volumes.pt` (16 generated `16x16x16` tensors; SHA-256 `a2acd134f83d98af0eb5eabebbb8f8d98bdfefee5ea04f7a5b0bdfc5495949fe`)
- Output: `runs/kaggle-001-collected/smoke-checkpoint.pt` (SHA-256 `6e40b7936c1ebe234f4c916aee2e845f4d9d87c1b3a0b69745077e57d63bb7cb`)
- Loss trace: `0.6630377` to `0.6629691`; no clinical metrics were produced

The listed public/gated clinical datasets are not present locally and are not included in this run. Their registry entries remain `training_enabled: false` until the owner records the exact source revision, access receipt, permitted use, checksum and patient-level split. This prevents the synthetic smoke checkpoint from being mistaken for a trained clinical reporting system.

## Hugging Face development storage

```powershell
python scripts/brain.py hf-init --namespace theivanth --receipt runs/hf-init-001.json
python scripts/brain.py export-manifest --root examples --file synthetic_study.json --classification synthetic --source-uri project://brain-reporting/synthetic-fixture --source-revision YOUR_GIT_COMMIT --origin "Handwritten synthetic fixture" --out runs/fixture-export.json
python scripts/brain.py hf-publish --root examples --manifest runs/fixture-export.json --repo-id theivanth/brain-reporting-dev-data --repo-type dataset --receipt runs/hf-fixture-001.json
```

`hf-init` creates or verifies private `brain-reporting-dev-data` and `brain-reporting-artifacts` repositories. Publishing uses a manifest-addressed bundle path and records the exact remote commit revision. Existing public destinations are refused. The uploader never recursively uploads the workspace. See the official [repository guide](https://huggingface.co/docs/huggingface_hub/en/guides/repository) and [commit API](https://huggingface.co/docs/huggingface_hub/en/package_reference/hf_api).

An export classification is a human declaration, not automated de-identification or proof of permission. De-identified hospital data remains local under this project's boundary. Private cloud repositories are still outside the hospital. On-prem network isolation must be enforced by deployment/firewall policy; `configs/onprem.json` describes the target and does not itself enforce a network sandbox.

## Implementation and validation

- [Architecture and deployment boundaries](docs/architecture.md)
- [Provisioned resources and initial revisions](docs/provisioning.md)
- [Input, report and provenance contracts](docs/data_contracts.md)
- [Separate CT/MRI and voice evaluation](docs/evaluation.md)
- [Dataset registry and staged training plan](docs/dataset_plan.md)
- [Milestones and remaining decisions](docs/roadmap.md)

The CT/MR templates are placeholders awaiting department configuration. Voice support currently compares supplied text and confirms edits; it does not transcribe audio. Indian English and Hindi/Gujarati code-mixing need dedicated evaluation. The proposed under-ten-second draft target remains unvalidated. No automatic signing, diagnosis release or patient-summary distribution is implemented.
