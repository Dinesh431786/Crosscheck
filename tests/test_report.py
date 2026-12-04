import json

import pytest

from tests.conftest import make_golden_bundle
from crosscheck import serial
from crosscheck.package import write_task
from crosscheck.report import collect, render_report, update_readme_results, write_dossier

RUBRIC = ["Working implementation", "Accuracy &amp; validation", "Meaningful variation",
          "Originality &amp; engineering", "Practical impact"]


@pytest.fixture
def run(tmp_path, click_profile):
    bundle = make_golden_bundle(p2p=["tests/test_basic.py::p"])
    tasks = tmp_path / "tasks"
    task_dir = write_task(bundle, click_profile, tasks)
    run_dir = tmp_path / "runs" / "main"
    run_dir.mkdir(parents=True)
    gates = [{"gate": "mutation", "passed": True, "score": 0.9, "details": {"total": 20, "killed": 18}},
             {"gate": "leakage", "passed": True, "score": 2.0, "details": {}}]
    quality = [{"gate": "harbor_lint", "passed": True, "score": None, "details": {"findings": []}},
               {"gate": "solver_panel", "passed": True, "score": None,
                "details": {"rewards": {"anthropic/claude-opus-5-5": 1.0, "openai/gpt-6.2-sol": 0.5},
                            "difficulty": "medium", "rulings": []}}]
    state = {
        "_run": {"baseline": ["tests/test_basic.py::p"], "selection": ["card-s1"],
                 "diversity": {"pairs": {}, "too_similar": [], "summary": {"pairs": 0}}},
        "s1": {"card": serial.card_to(bundle.card), "spec": serial.spec_to(bundle.spec),
               "consensus": {"status": "agreed", "rounds": 2, "rulings": [{"verdict": "test_wrong", "explanation": "x"}]},
               "gates": gates, "harbor": {"nop": [0.0, 0.0, 0.0], "oracle": [1.0, 1.0, 1.0]}, "quality": quality,
               "validated": {"slug": bundle.slug, "task_dir": str(task_dir), "bundle": serial.bundle_to(bundle)}},
        "s2": {"dropped": "consensus: no agreement after 3 rounds"},
    }
    (run_dir / "state.json").write_text(json.dumps(state))
    (run_dir / "summary.json").write_text(json.dumps({
        "status": "complete", "shipped": [bundle.slug], "dropped": {"s2": state["s2"]["dropped"]},
        "funnel": {"seeds": 2, "novel": 2, "selected": 2, "shipped": 1}, "cost": {"anthropic": 3.2, "azure": 1.1}}))
    return {"run_dir": run_dir, "tasks": tasks, "task_dir": task_dir}


def test_report_has_rubric_sections(run, tmp_path):
    out = tmp_path / "report.html"
    render_report(collect(run["run_dir"], run["tasks"]), out)
    html = out.read_text(encoding="utf-8")
    for heading in RUBRIC:
        assert heading in html, heading
    assert "intrange-step" in html and "medium" in html and "test_wrong" in html


def test_report_renders_with_partial_run(run, tmp_path):
    data = collect(run["run_dir"], run["tasks"], validation_dir=tmp_path / "missing", ledger_path=tmp_path / "none")
    out = tmp_path / "report.html"
    render_report(data, out)
    assert "not run" in out.read_text(encoding="utf-8")


def test_dossier_written_and_lint_still_clean(run):
    from harbor.lint.task import lint_task

    data = collect(run["run_dir"], run["tasks"])
    write_dossier(run["task_dir"], data["tasks"][0])
    assert (run["task_dir"] / "dossier" / "README.md").exists()
    assert json.loads((run["task_dir"] / "dossier" / "dossier.json").read_text())["slug"] == "intrange-step"
    assert list(lint_task(run["task_dir"])) == []


def test_repaired_revision_is_reported(run):
    state_path = run["run_dir"] / "state.json"
    state = json.loads(state_path.read_text())
    s1 = state["s1"]
    s1["gates:1"] = [dict(g, score=0.95) if g["gate"] == "mutation" else g for g in s1["gates"]]
    s1["harbor:1"] = {"nop": [0.0, 0.0, 0.0], "oracle": [1.0, 1.0, 1.0], "rev": 1}
    s1["quality:1"] = s1["quality"]
    s1["validated:1"] = s1.pop("validated")
    state_path.write_text(json.dumps(state))
    task = collect(run["run_dir"], run["tasks"])["tasks"][0]
    assert next(g for g in task["gates"] if g["gate"] == "mutation")["score"] == 0.95
    assert task["harbor"].get("rev") == 1 and task["difficulty"] == "medium"


def test_run_ledger_wins_over_a_shared_workdir_ledger(run, tmp_path):
    """The workdir ledger is shared by every run (and smoke tests); the run's own copy is the one to report."""
    shared = tmp_path / "work" / "llm-ledger.jsonl"
    shared.parent.mkdir()
    shared.write_text(json.dumps({"provider": "anthropic", "role": "smoke", "cost_usd": 0.5}) + "\n")
    (run["run_dir"] / "llm-ledger.jsonl").write_text(
        json.dumps({"provider": "azure", "role": "test_author", "cost_usd": 2.0}) + "\n")
    data = collect(run["run_dir"], run["tasks"], ledger_path=shared)
    assert data["ledger"] == [("azure · test_author", 2.0)]


def test_ledger_committed_with_the_run_is_used(run, tmp_path):
    entry = {"provider": "anthropic", "role": "spec_author", "cost_usd": 1.25}
    (run["run_dir"] / "llm-ledger.jsonl").write_text(json.dumps(entry) + "\n")
    data = collect(run["run_dir"], run["tasks"], ledger_path=tmp_path / "missing" / "llm-ledger.jsonl")
    assert data["ledger"] == [("anthropic · spec_author", 1.25)]


README = "# X\n\n<!-- RESULTS:START -->\nold text\n<!-- RESULTS:END -->\n\nrest\n"


def test_readme_results_block_is_regenerated(run, tmp_path):
    data = collect(run["run_dir"], run["tasks"])
    readme = tmp_path / "README.md"
    readme.write_text(README, encoding="utf-8")
    assert update_readme_results(readme, data) is True
    text = readme.read_text(encoding="utf-8")
    assert "old text" not in text and text.endswith("rest\n")
    block = text.split("<!-- RESULTS:START -->")[1].split("<!-- RESULTS:END -->")[0]
    assert "[`click-intrange-step`](tasks/click-intrange-step)" in block
    assert "| 90% |" in block  # mutation kill rate
    assert "0.0 0.0 0.0" in block and "1.0 1.0 1.0" in block
    assert "Claude 1.0 · GPT 0.5" in block and "medium" in block
    assert "$4.30" in block  # 3.2 + 1.1
    assert "consensus: no agreement after 3 rounds" in block


def test_readme_without_markers_is_left_alone(run, tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text("# no markers\n", encoding="utf-8")
    assert update_readme_results(readme, collect(run["run_dir"], run["tasks"])) is False
    assert readme.read_text(encoding="utf-8") == "# no markers\n"


def test_readme_block_shows_source_and_measured_variation(run):
    from crosscheck.report import results_markdown

    data = collect(run["run_dir"], run["tasks"])
    data["tasks"][0]["seed"] = "https://github.com/pallets/click/issues/1279"
    data["diversity"] = {"summary": {"pairs": 10, "mean_function_distance": 1.0, "mean_spec_distance": 0.774,
                                     "same_category_pairs": 0, "too_similar": 0}}
    md = results_markdown(data)
    assert "| Source |" in md and "[issue #1279](https://github.com/pallets/click/issues/1279)" in md
    assert "no two tasks change a common function" in md and "0.77" in md
    assert "counted from the run record under the current gate rules" in md
    data["tasks"][0]["seed"] = "llm-3"
    assert "| model idea |" in results_markdown(data)


def test_results_block_names_the_run_it_reports(run, tmp_path):
    import shutil

    from crosscheck.report import results_markdown

    clean = tmp_path / "runs" / "clean"
    shutil.copytree(run["run_dir"], clean)
    md = results_markdown(collect(clean, run["tasks"]))
    assert md.startswith("**Run `clean`** (`runs/clean`") and "Main run" not in md


def test_variation_is_measured_over_shipped_tasks_only(run):
    """The pipeline measures every validated candidate; the README table lists only the shipped ones, so the
    variation line must use the same set."""
    state_path, summary_path = run["run_dir"] / "state.json", run["run_dir"] / "summary.json"
    state, summary = json.loads(state_path.read_text()), json.loads(summary_path.read_text())
    state["_run"]["diversity"] = {
        "pairs": {"intrange-step|other": {"same_category": True, "function_jaccard": 0.2, "spec_jaccard": 0.5},
                  "intrange-step|unshipped": {"same_category": False, "function_jaccard": 0.0, "spec_jaccard": 0.1},
                  "other|unshipped": {"same_category": True, "function_jaccard": 0.9, "spec_jaccard": 0.9}},
        "too_similar": [["other", "unshipped"]],
        "summary": {"pairs": 3, "mean_function_distance": 0.633, "mean_spec_distance": 0.5,
                    "same_category_pairs": 2, "too_similar": 1}}
    summary["shipped"] = ["intrange-step", "other"]
    state_path.write_text(json.dumps(state))
    summary_path.write_text(json.dumps(summary))
    assert collect(run["run_dir"], run["tasks"])["diversity"]["summary"] == {
        "pairs": 1, "mean_function_distance": 0.8, "mean_spec_distance": 0.5, "same_category_pairs": 1,
        "too_similar": 0}


def test_valid_tasks_beyond_the_target_are_listed(run):
    """A candidate that passed every gate but was not shipped (the run's target was reached) is not a drop;
    the README must still say where it went."""
    from crosscheck.report import results_markdown

    state_path = run["run_dir"] / "state.json"
    state = json.loads(state_path.read_text())
    spare = json.loads(json.dumps(state["s1"]))
    spare["validated"]["slug"] = "spare-task"
    state["s3"] = spare
    state_path.write_text(json.dumps(state))
    data = collect(run["run_dir"], run["tasks"])
    assert data["spare"] == ["spare-task"]
    assert ("Passed every check but not shipped (the run's target of 1 tasks was reached; ranked by score): "
            "`spare-task`") in results_markdown(data)


def test_repeated_api_errors_collapse_into_one_line(run):
    """A provider outage drops many candidates with the same error; the README names it once, says it was not a
    quality gate, and lists the candidates, instead of repeating the raw error for each one."""
    from crosscheck.report import results_markdown

    data = collect(run["run_dir"], run["tasks"])
    err = ("error: PermissionDeniedError: Error code: 403 - {'type': 'error', 'error': {'type': 'permission_error', "
           "'message': 'model: \"m\" is suspended for this organization until 2026-12-03T18:18:04Z. The suspension "
           "is temporary.', 'details': {'error_code': 'model_access_suspended'}}}")
    data["dropped"] = [("a", err), ("b", err), ("c", "consensus: no agreement after 3 rounds")]
    md = results_markdown(data)
    assert md.count("PermissionDeniedError") == 1
    assert ("- 2 stopped by an API error, not by a quality gate (PermissionDeniedError: Error code: 403: model: "
            "\"m\" is suspended for this organization until 2026-12-03T18:18:04Z. The suspension is temporary.): "
            "`a`, `b`") in md
    assert "- `c`: consensus: no agreement after 3 rounds" in md


def test_readme_marker_parameter(run, tmp_path):
    from crosscheck.report import results_markdown

    readme = tmp_path / "README.md"
    readme.write_text("<!-- RESULTS:START -->\nclick\n<!-- RESULTS:END -->\n<!-- ZOD:START -->\nold\n<!-- ZOD:END -->\n",
                      encoding="utf-8")
    data = collect(run["run_dir"], run["tasks"], repo_label="zod v4.5.4")
    data["tasks_dir"], data["report"] = "tasks-zod", "reports/zod-report.html"
    assert update_readme_results(readme, data, marker="ZOD") is True
    text = readme.read_text(encoding="utf-8")
    assert "\nclick\n" in text and "\nold\n" not in text
    zod = text.split("<!-- ZOD:START -->")[1]
    assert "(tasks-zod/click-intrange-step)" in zod and "reports/zod-report.html" in zod
    data["dropped"] = [("x", "novelty: exists")]
    assert "already in zod v4.5.4" in results_markdown(data)
