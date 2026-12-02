from typer.testing import CliRunner

from crosscheck.cli import app


def test_version():
    result = CliRunner().invoke(app, ["--version"])
    assert result.exit_code == 0
    assert "0.1.0" in result.output


def test_generate_can_use_a_separate_llm_cache(monkeypatch, tmp_path):
    """A fresh cache directory forces every model call to be live (no recorded responses reused)."""
    import crosscheck.llm.client as client_mod

    seen = {}

    def fake_make_client(cache_dir, ledger_path, replay=False, env_file=None):
        seen["cache_dir"] = cache_dir
        raise SystemExit(0)  # stop before any factory work

    monkeypatch.setattr(client_mod, "make_client", fake_make_client)
    CliRunner().invoke(app, ["generate", "--cache", str(tmp_path / "fresh"), "--run-id", "x"])
    assert seen["cache_dir"] == tmp_path / "fresh"
