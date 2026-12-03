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


def test_solve_records_spend_in_its_own_ledger(monkeypatch, tmp_path):
    """An experiment's spend must not be added to a factory run's cost."""
    import crosscheck.llm.client as client_mod

    seen = {}

    def fake_make_client(cache_dir, ledger_path, replay=False, env_file=None):
        seen["ledger"] = ledger_path
        raise SystemExit(0)

    monkeypatch.setattr(client_mod, "make_client", fake_make_client)
    CliRunner().invoke(app, ["solve", str(tmp_path), "--out", str(tmp_path / "exp")])
    assert seen["ledger"] == tmp_path / "exp" / "llm-ledger.jsonl"


def test_report_defaults_to_the_submitted_run(monkeypatch):
    """tasks/ holds the clean run's packages; a bare `crosscheck report` must not write another run's
    dossiers into them."""
    from pathlib import Path

    import crosscheck.report as report_mod

    seen = {}

    def fake_collect(run_dir, tasks_dir, **kwargs):
        seen["run_dir"], seen["tasks_dir"] = run_dir, tasks_dir
        raise SystemExit(0)

    monkeypatch.setattr(report_mod, "collect", fake_collect)
    CliRunner().invoke(app, ["report"])
    assert seen == {"run_dir": Path("runs") / "clean", "tasks_dir": Path("tasks")}


def test_cli_seeds_command(monkeypatch, tmp_path):
    import crosscheck.stages.seeds as seeds_mod

    seen = {}

    def fake_snapshot(slug, out):
        seen.update(slug=slug, out=out)
        return ["a", "b"]

    monkeypatch.setattr(seeds_mod, "snapshot_issues", fake_snapshot)
    result = CliRunner().invoke(app, ["seeds", "--repo", "colinhacks/zod", "--out", str(tmp_path / "s.json")])
    assert result.exit_code == 0, result.output
    assert seen == {"slug": "colinhacks/zod", "out": tmp_path / "s.json"} and "2 open issues" in result.output
