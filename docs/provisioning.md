# Provisioned development resources

Provisioning started on 2026-12-08. These are development resources; no hospital data has been uploaded.

| Resource | Location | Initial verification |
| --- | --- | --- |
| Git source | [Theivanth/Brain-AI-Assisted](https://github.com/Theivanth/Brain-AI-Assisted) | Source pushed; first GitHub Actions run passed |
| Kaggle GPU | [Brain Reporting GPU Smoke](https://www.kaggle.com/code/theivanth/brain-reporting-gpu-smoke) | Private, internet disabled, version 1 completed on Tesla T4 |
| Hugging Face dataset | [brain-reporting-dev-data](https://huggingface.co/datasets/theivanth/brain-reporting-dev-data) | Private; synthetic study fixture uploaded |
| Hugging Face artifacts | [brain-reporting-artifacts](https://huggingface.co/theivanth/brain-reporting-artifacts) | Private; synthetic report outputs and provenance uploaded |

The Kaggle run is an infrastructure smoke test on generated random tensors, not a medical model. Current run state and verified output receipt are recorded locally under `runs/`. Provider availability can change.

## Initial immutable records

- Synthetic fixture dataset commit: `9a47c8462afc4c4959d4d53e0480d210d0232471`.
- Synthetic report artifact commit: `571fc3a4a6818450b66c7d9e0b77c277df5cbd50`.
- Dataset bundle manifest: `2cdea0e90c4233d81e8adb570fa4398fe08f4416aa3e8ce2a3af43df0e04628e`.
- Report artifact bundle manifest: `cd9a9ae05aa9ef8154f03e7e75b2c97d799642ccb6f7d55c563110a82e266c12`.
- Kaggle submission manifest: `6cd5b9064e04e21a45ced2be2654497b88b9777dcce66fc9437a00f4a27a3eb4`.
- Kaggle collection receipt: `runs/kaggle-001-collected/collection-receipt.json`.
- Kaggle output manifest: `5c1a3dfa9aa0855ed5aa42a926dd44e846cc30a23589fb62725dbcb7b1383d15`.
- Verified Kaggle data artifact commit: `ff065e8cfe9408761adf90d26b4deb3e76ea18bc`.
- Verified Kaggle model artifact commit: `1cf8b14b17898af393c2979957c0bacd8ad61a7a`.

Local receipts: `runs/hf-init-001.json`, `runs/hf-fixture-001.json`, `runs/hf-demo-001.json`, `runs/hf-kaggle-data-001.json`, `runs/hf-kaggle-model-001.json`, and `runs/kaggle-001/submission-receipt.json`. Credentials are in the ignored `.env` and are not part of these records or Git.

The initial report is available locally at `runs/demo-001/report.txt`; its input and template snapshots are verified by `runs/demo-001/manifest.json`. This is supplied-observation report assembly on fictional data, not image interpretation.
