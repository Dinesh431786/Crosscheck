import json

import pytest

from tests.conftest import GOLDEN, GOLDEN_F2P, make_golden_bundle
from crosscheck.gates.harbor_checks import lint_gate, parse_check_report
from crosscheck.gates.mutation import rescore_with_equivalents
from crosscheck.gates.overfit import overfit_gate
from crosscheck.gates.semantic import apply_edit, semantic_gate
from crosscheck.gates.solvers import difficulty, solver_gate
from crosscheck.harbor_runner import HarborRun
from crosscheck.llm.client import LLMResponse
from crosscheck.models import GateResult

TYPES = "src/click/types.py"


class FakeLLM:
    def __init__(self, data):
        self.data = data
        self.calls = []

    def complete(self, **kwargs):
        self.calls.append(kwargs)
        return LLMResponse(json.dumps(self.data), self.data, 1, 1, 0.0, False)


class OverlaySandbox:
    """F2P pass unless an overlaid file contains a 'BREAK' marker."""

    def __init__(self, cheat_passes=False):
        self.cheat_passes = cheat_passes
        self.calls = []

    def run_tests(self, *, patch, test_files, overlay=None, runs=1, extra_shell="", select=None):
        self.calls.append({"patch": patch, "overlay": overlay, "select": select})
        broken = any("BREAK" in text for text in (overlay or {}).values())
        if patch is None:  # cheater path: base + overlay; cheat_passes is True/False or a number of tests
            n = len(GOLDEN_F2P) if self.cheat_passes is True else int(self.cheat_passes)
            return [{t: "passed" if i < n else "failed" for i, t in enumerate(GOLDEN_F2P)}]
        return [{t: "failed" if broken else "passed" for t in GOLDEN_F2P}]


@pytest.fixture
def bundle():
    return make_golden_bundle(p2p=[])


@pytest.fixture
def repo(tmp_path):
    """Minimal fake repo containing the pre-patch types.py lines the golden patch touches."""
    from tests.test_seeds import CLICK

    if not (CLICK / TYPES).exists():
        pytest.skip("local click clone missing")
    return CLICK


def test_apply_edit_requires_unique_match():
    assert apply_edit("a b a", "b", "c") == "a c a"
    assert apply_edit("a b a", "a", "c") is None
    assert apply_edit("a b a", "zzz", "c") is None


def _variants(*replacements):
    return {"variants": [{"description": f"v{i}", "file": TYPES, "search": "if (rv - base) % self.step != 0:",
                          "replace": r} for i, r in enumerate(replacements)]}


def test_semantic_all_killed_passes(bundle, repo):
    llm = FakeLLM(_variants("if (rv - base) % self.step != 0 and 'BREAK':", "if (rv - base) % self.step > 1:  # BREAK"))
    result = semantic_gate(bundle, OverlaySandbox(), llm, repo, model="gpt")
    assert result.passed and result.score == 1.0
    assert llm.calls[0]["provider"] == "azure"


def test_semantic_survivor_fails(bundle, repo):
    llm = FakeLLM(_variants("if (rv - base) % self.step != 0 and 'BREAK':", "if (rv - base) % self.step != 0 and True:"))
    result = semantic_gate(bundle, OverlaySandbox(), llm, repo, model="gpt")
    assert not result.passed
    assert result.details["survivors"][0]["description"] == "v1"


def test_semantic_invalid_edits_are_skipped(bundle, repo):
    llm = FakeLLM({"variants": [{"description": "bad", "file": TYPES, "search": "NOT IN FILE", "replace": "x"}]})
    result = semantic_gate(bundle, OverlaySandbox(), llm, repo, model="gpt")
    assert not result.passed and result.details["invalid"] == 1


def _cheat():
    return {"edits": [{"file": TYPES, "search": "    name = \"integer range\"\n",
                       "replace": "    name = \"integer range\"\n    step = None  # hack\n"}]}


def test_overfit_detected_fails_gate(bundle, repo):
    result = overfit_gate(bundle, OverlaySandbox(cheat_passes=True), FakeLLM(_cheat()), repo, model="gpt")
    assert not result.passed


def test_overfit_rejected_passes(bundle, repo):
    sandbox = OverlaySandbox(cheat_passes=False)
    result = overfit_gate(bundle, sandbox, FakeLLM(_cheat()), repo, model="gpt")
    assert result.passed
    assert sandbox.calls[0]["patch"] is None and sandbox.calls[0]["select"]


def test_partial_cheat_above_half_fails_gate(bundle, repo):
    result = overfit_gate(bundle, OverlaySandbox(cheat_passes=3), FakeLLM(_cheat()), repo, model="gpt")
    assert result.score == 0.75 and not result.passed  # 3 of 4 feature tests won by hard-coding examples


def test_partial_cheat_at_half_passes_gate(bundle, repo):
    result = overfit_gate(bundle, OverlaySandbox(cheat_passes=2), FakeLLM(_cheat()), repo, model="gpt")
    assert result.score == 0.5 and result.passed


def test_difficulty_labels():
    assert difficulty([1.0, 1.0]) == "easy"
    assert difficulty([1.0, 0.5]) == "medium"
    assert difficulty([0.0, 0.25]) == "hard"
    assert difficulty([None, None]) == "unknown"


def _fake_run(rewards):
    def run(task_dir, agent, out_dir, k=1, model=None, env=None, agent_kwargs=None, timeout=0):
        return HarborRun(agent=agent, rewards=[rewards[model]], job_dir=out_dir, trial_dirs=[])
    return run


def test_overspecified_ruling_fails_gate(tmp_path, bundle):
    run = _fake_run({"a": 1.0, "b": 0.5})
    result = solver_gate(tmp_path, ["a", "b"], tmp_path, bundle=bundle, run_fn=run,
                         judge_fn=lambda model, run_: {"verdict": "test_overspecified", "explanation": "x"})
    assert not result.passed
    assert result.details["difficulty"] == "medium"


def test_solver_wrong_ruling_passes(tmp_path, bundle):
    run = _fake_run({"a": 1.0, "b": 0.0})
    result = solver_gate(tmp_path, ["a", "b"], tmp_path, bundle=bundle, run_fn=run,
                         judge_fn=lambda model, run_: {"verdict": "solver_wrong", "explanation": "x"})
    assert result.passed
    assert result.details["rewards"] == {"a": 1.0, "b": 0.0}


def test_equivalent_mutants_excluded_from_score():
    original = GateResult("mutation", False, 0.75, {"total": 4, "killed": 3, "threshold": 0.8,
                                                    "survivors": [{"description": "x"}]})
    rescored = rescore_with_equivalents(original, equivalent=1)
    assert rescored.passed and rescored.score == 1.0
    assert rescored.details["equivalent"] == 1


def test_parse_harbor_check_output(tmp_path):
    report = {"results": [{"task_name": "click-x", "error": None, "cost_usd": 0.1, "checks": {
        "typos": {"outcome": "pass", "explanation": "ok"},
        "hardcoded_solution": {"outcome": "fail", "explanation": "echo"},
        "structured_data_schema": {"outcome": "not_applicable", "explanation": "n/a"},
    }}]}
    path = tmp_path / "check_report.json"
    path.write_text(json.dumps(report))
    result = parse_check_report(path)
    assert not result.passed
    assert result.score == 0.5
    assert result.details["failed"] == ["hardcoded_solution"]


def test_lint_gate_golden(tmp_path, bundle, click_profile):
    from crosscheck.package import write_task

    task = write_task(bundle, click_profile, tmp_path)
    assert lint_gate(task).passed
