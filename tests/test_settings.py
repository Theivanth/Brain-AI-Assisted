import os

from brain_reporting.settings import load_credentials


def test_env_load_is_allowlisted_and_does_not_override_process(tmp_path, monkeypatch):
    monkeypatch.setenv("KAGGLE_API_TOKEN", "existing")
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.delenv("ARBITRARY_KEY", raising=False)
    path = tmp_path / ".env"
    path.write_text('KAGGLE_API_TOKEN=other\nHF_TOKEN="local-test-value"\nARBITRARY_KEY=blocked\n', encoding="utf-8")
    load_credentials(path)
    assert os.environ["KAGGLE_API_TOKEN"] == "existing"
    assert os.environ["HF_TOKEN"] == "local-test-value"
    assert "ARBITRARY_KEY" not in os.environ


def test_blank_values_are_not_set(tmp_path, monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    path = tmp_path / ".env"
    path.write_text("HF_TOKEN=\n", encoding="utf-8")
    load_credentials(path)
    assert "HF_TOKEN" not in os.environ
