"""Validate the fail-closed dataset registry without accessing or downloading data."""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlsplit


REQUIRED = {"id", "name", "url", "modality", "tasks", "role", "access", "license_observed", "training_enabled", "notes"}
ALLOWED_MODALITIES = {"CT", "MR", "TEXT", "TABULAR", "AUDIO"}


def validate(path: str | Path = "configs/datasets.json") -> dict:
    registry_path = Path(path)
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    if registry.get("schema_version") != "brain-reporting.dataset-registry.v1":
        raise ValueError("unsupported dataset registry schema")
    policy = registry.get("policy")
    if not isinstance(policy, dict) or policy.get("download_enabled") is not False or policy.get("training_enabled_by_default") is not False:
        raise ValueError("registry must be fail-closed for downloads and training")
    datasets = registry.get("datasets")
    if not isinstance(datasets, list) or not datasets:
        raise ValueError("registry must contain datasets")
    ids = set()
    for item in datasets:
        if not isinstance(item, dict) or set(item) != REQUIRED:
            raise ValueError("dataset entry has missing or unexpected fields")
        if item["id"] in ids:
            raise ValueError("dataset ids must be unique")
        ids.add(item["id"])
        parsed = urlsplit(item["url"])
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError(f"dataset URL must be absolute HTTP(S): {item['id']}")
        if not isinstance(item["modality"], list) or not item["modality"] or not set(item["modality"]).issubset(ALLOWED_MODALITIES):
            raise ValueError(f"invalid modality declaration: {item['id']}")
        if not isinstance(item["tasks"], list) or not item["tasks"] or any(not isinstance(value, str) or not value for value in item["tasks"]):
            raise ValueError(f"invalid task declaration: {item['id']}")
        if item["training_enabled"] is not False:
            raise ValueError(f"dataset is enabled before manual review: {item['id']}")
        for field in ("id", "name", "role", "access", "license_observed", "notes"):
            if not isinstance(item[field], str) or not item[field].strip():
                raise ValueError(f"missing dataset field: {item['id']}.{field}")
    return {"datasets": len(datasets), "training_enabled": 0, "download_enabled": False}


if __name__ == "__main__":
    print(json.dumps(validate(), indent=2, sort_keys=True))
