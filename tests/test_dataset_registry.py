import json
from pathlib import Path

import pytest

from scripts.validate_dataset_registry import validate


def test_checked_in_registry_is_fail_closed():
    result = validate()
    assert result["datasets"] == 16
    assert result["training_enabled"] == 0
    assert result["download_enabled"] is False


def test_registry_rejects_enabled_dataset():
    repo_root = Path(__file__).resolve().parents[1]
    source = json.loads((repo_root / "configs" / "datasets.json").read_text(encoding="utf-8"))
    source["datasets"][0]["training_enabled"] = True
    path = repo_root / "tests" / ".tmp_dataset_registry.json"
    try:
        path.write_text(json.dumps(source), encoding="utf-8")
        with pytest.raises(ValueError, match="enabled"):
            validate(path)
    finally:
        path.unlink(missing_ok=True)
