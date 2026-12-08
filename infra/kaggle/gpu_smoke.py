"""Synthetic CUDA plumbing test. No clinical data, diagnosis, or performance claim.

Local preparation prepends RUN_SPEC with the exact source commit and configuration.
The managed Kaggle environment is observed and saved, not silently treated as pinned.
"""
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import random
import subprocess
import time

os.environ["CUBLAS_WORKSPACE_CONFIG"] = ":4096:8"
import torch


def save_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main():
    spec = globals().get("RUN_SPEC")
    if not spec:
        raise RuntimeError("Prepare this job with brain kaggle-prepare first")
    out = Path("/kaggle/working")
    if not torch.cuda.is_available():
        raise RuntimeError("GPU requested, but CUDA is unavailable; refusing CPU success")
    seed = spec["seed"]
    random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    generator = torch.Generator().manual_seed(seed)
    # Toy random volumes and arbitrary labels solely exercise training/checkpoint I/O.
    volumes = torch.randn(16, 1, 16, 16, 16, generator=generator)
    labels = (volumes.mean(dim=(1, 2, 3, 4)) > 0).long()
    torch.save({"volumes": volumes, "labels": labels, "synthetic": True}, out / "synthetic-volumes.pt")
    model = torch.nn.Sequential(
        torch.nn.Conv3d(1, 4, 3, padding=1), torch.nn.ReLU(),
        torch.nn.AdaptiveAvgPool3d(1), torch.nn.Flatten(), torch.nn.Linear(4, 2),
    ).cuda()
    optimizer = torch.optim.SGD(model.parameters(), lr=0.01)
    x, y = volumes.cuda(), labels.cuda()
    torch.cuda.synchronize()
    start = time.perf_counter()
    losses = []
    for _ in range(spec["steps"]):
        optimizer.zero_grad(set_to_none=True)
        loss = torch.nn.functional.cross_entropy(model(x), y)
        loss.backward()
        optimizer.step()
        losses.append(float(loss.detach().cpu()))
    torch.cuda.synchronize()
    elapsed = time.perf_counter() - start
    torch.save({"state_dict": model.cpu().state_dict(), "run_spec": spec}, out / "smoke-checkpoint.pt")
    runtime = {
        "python": platform.python_version(), "torch": torch.__version__,
        "cuda": torch.version.cuda, "cudnn": torch.backends.cudnn.version(),
        "gpu": torch.cuda.get_device_name(0), "gpu_count": torch.cuda.device_count(),
        "deterministic_algorithms": True, "cublas_workspace_config": os.environ["CUBLAS_WORKSPACE_CONFIG"],
        "packages": sorted((d.metadata.get("Name", "unknown"), d.version) for d in importlib.metadata.distributions()),
    }
    try:
        runtime["driver"] = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"], text=True
        ).strip().splitlines()
    except (OSError, subprocess.CalledProcessError):
        runtime["driver"] = None
    save_json(out / "run-spec.json", spec)
    save_json(out / "runtime.json", runtime)
    save_json(out / "metrics.json", {
        "purpose": "synthetic GPU infrastructure smoke test", "clinical_metrics": None,
        "elapsed_training_seconds": elapsed, "losses": losses,
        "latency_target_measured": False,
    })
    files = ["synthetic-volumes.pt", "smoke-checkpoint.pt", "run-spec.json", "runtime.json", "metrics.json"]
    manifest = {"schema_version": "brain-reporting.kaggle-output.v1", "classification": "synthetic", "files": []}
    for name in files:
        path = out / name
        manifest["files"].append({"path": name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "size_bytes": path.stat().st_size})
    save_json(out / "output-manifest.json", manifest)
    print(json.dumps({"status": "success", "gpu": runtime["gpu"], "output_files": files}))


if __name__ == "__main__":
    main()
