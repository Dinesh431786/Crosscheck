import difflib
from pathlib import Path

import pytest

from tests.conftest import GOLDEN, make_golden_bundle
from triadforge.gates.leakage import leakage_gate, max_shared_run
from triadforge.gates.mutation import added_lines, mechanical_mutants, mutation_gate

BASE = "def f(x):\n    return x\n"
NEW = (
    "def f(x):\n"
    "    if x > 0:\n"
    "        raise ValueError('positive')\n"
    "    return x + 1\n"
)


def _patch(old: str, new: str, path: str = "src/pkg/a.py") -> str:
    return "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), f"a/{path}", f"b/{path}"))


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "src" / "pkg").mkdir(parents=True)
    (tmp_path / "src" / "pkg" / "a.py").write_text(BASE)
    return tmp_path


def test_added_lines_from_hunks():
    assert added_lines(_patch(BASE, NEW)) == {"src/pkg/a.py": {2, 3, 4}}


def test_mutants_only_on_added_lines(repo):
    mutants = mechanical_mutants(repo, _patch(BASE, NEW))
    assert mutants
    for mutant in mutants:
        changed = {i + 1 for i, (a, b) in enumerate(zip(NEW.splitlines(), mutant.new_text.splitlines())) if a != b}
        assert changed <= {2, 3, 4}, mutant


def test_compare_swap(repo):
    texts = [m.new_text for m in mechanical_mutants(repo, _patch(BASE, NEW)) if m.operator == "compare"]
    assert any("if x >= 0:" in t for t in texts)


def test_return_none(repo):
    texts = [m.new_text for m in mechanical_mutants(repo, _patch(BASE, NEW)) if m.operator == "return_none"]
    assert any("return None" in t for t in texts)


def test_statement_delete_removes_raise(repo):
    texts = [m.new_text for m in mechanical_mutants(repo, _patch(BASE, NEW)) if m.operator == "delete"]
    assert any("raise ValueError" not in t and "        pass" in t for t in texts)


def test_mutants_are_valid_python_and_unique(repo):
    import ast

    mutants = mechanical_mutants(repo, _patch(BASE, NEW))
    for mutant in mutants:
        ast.parse(mutant.new_text)
    assert len({m.new_text for m in mutants}) == len(mutants)


def test_limit_respected(repo):
    assert len(mechanical_mutants(repo, _patch(BASE, NEW), limit=2)) == 2


IMPL = _patch(BASE, "def f(x):\n    total = compute_weighted_score(x, alpha, beta) * scale_factor + offset\n    return total\n")


def test_leakage_detects_copied_code():
    instruction = "Implement it as total = compute_weighted_score(x, alpha, beta) * scale_factor + offset please"
    assert max_shared_run(instruction, IMPL, allowed=set()) >= 8


def test_leakage_allows_interface_names():
    instruction = "Implement it as total = compute_weighted_score(x, alpha, beta) * scale_factor + offset please"
    allowed = {"total", "compute_weighted_score", "x", "alpha", "beta", "scale_factor", "offset"}
    assert max_shared_run(instruction, IMPL, allowed=allowed) < 8


def test_leakage_ignores_string_literals():
    patch = _patch(BASE, "def f(x):\n    raise ValueError('the value is not a multiple of the step from the base')\n")
    instruction = "fails with the message `the value is not a multiple of the step from the base`"
    assert max_shared_run(instruction, patch, allowed=set()) < 8


def test_leakage_gate_golden_passes():
    bundle = make_golden_bundle(p2p=[])
    result = leakage_gate(bundle)
    assert result.passed, result.details


@pytest.mark.docker
def test_mutation_gate_golden(tmp_path, click_profile):
    from triadforge.repo import ensure_checkout
    from triadforge.sandbox import Sandbox

    repo = ensure_checkout(click_profile, tmp_path / "repos")
    bundle = make_golden_bundle(p2p=[])
    result = mutation_gate(bundle, Sandbox(click_profile, tmp_path / "sb"), repo)
    assert result.details["total"] >= 5
    assert result.score >= 0.8, result.details
