from brain_reporting import cli


def test_demo_rejects_dirty_source_before_creating_output(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "capture_run_context", lambda *a, **k: {
        "git": {"commit": "a" * 40, "dirty": True}
    })
    out = tmp_path / "demo"
    assert cli.main(["demo", "--out", str(out)]) == 1
    assert "Commit source changes" in capsys.readouterr().err
    assert not out.exists()
