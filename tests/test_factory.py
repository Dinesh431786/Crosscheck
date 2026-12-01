import json

from tests.conftest import make_golden_bundle
from crosscheck.factory import LiveFactory, ledger_identity
from crosscheck.models import GateResult
from crosscheck.stages.authoring import RoleOutput
from crosscheck.stages.consensus import ConsensusResult


def test_ledger_identity_for_agent_models():
    assert ledger_identity("anthropic/claude-opus-5-5") == ("anthropic", "claude-opus-5-5")
    assert ledger_identity("openai/gpt-6.2-sol") == ("azure", "gpt-6.2-sol")


def _bare_factory(tmp_path, consensus_status="agreed"):
    """A LiveFactory without docker/LLM wiring: author and consensus are stubbed."""
    factory = object.__new__(LiveFactory)
    factory.run_dir = tmp_path
    factory.calls = {"author": [], "consensus": []}
    new_tests = RoleOutput(patch="", test_files={"tests/test_tf_x.py": "def test_a(): pass\n"})

    def author(role, spec, feedback=""):
        factory.calls["author"].append((role, feedback))
        return new_tests

    def consensus(spec, impl, tests):
        factory.calls["consensus"].append((impl.patch, tests.test_files))
        if consensus_status != "agreed":
            return ConsensusResult("dropped", 3, [{"verdict": "test_wrong"}], spec, impl.patch, tests.test_files,
                                   [], [], reason="no agreement after 3 rounds")
        return ConsensusResult("agreed", 2, [{"verdict": "impl_wrong", "explanation": "callable+iterable"}], spec,
                               "fixed patch\n", tests.test_files, ["tests/test_tf_x.py::test_a"], [])

    factory.author, factory.consensus = author, consensus
    return factory


SEMANTIC_FAILURE = [GateResult("semantic_mutants", False, 0.67,
                               {"survivors": [{"description": "keeps ctx.params edits when the provider raises"}]})]


def test_repair_runs_strengthened_tests_through_consensus(tmp_path):
    factory = _bare_factory(tmp_path)
    bundle = make_golden_bundle(p2p=["tests/test_basic.py::p"])
    repaired = factory.repair_tests(bundle, SEMANTIC_FAILURE)
    role, feedback = factory.calls["author"][0]
    assert role == "test_author" and "keeps ctx.params edits" in feedback
    assert factory.calls["consensus"][0][0] == bundle.solution_patch  # the shipped reference is re-checked
    assert repaired.solution_patch == "fixed patch\n"  # an impl_wrong ruling fixed the reference
    assert repaired.f2p == ["tests/test_tf_x.py::test_a"]
    assert repaired.metadata["test_repairs"] == 1
    assert repaired.metadata["repair_rulings"] == 1


def test_overfit_repair_feedback_names_the_share(tmp_path):
    factory = _bare_factory(tmp_path)
    cheat = [GateResult("overfit_probe", False, 0.9, {"cheat_passed": 9, "f2p": 10})]
    factory.repair_tests(make_golden_bundle(p2p=[]), cheat)
    feedback = factory.calls["author"][0][1]
    assert "9 of your 10 tests" in feedback and "beyond the instruction's examples" in feedback


def test_repair_gives_up_and_notes_why(tmp_path):
    factory = _bare_factory(tmp_path, consensus_status="dropped")
    bundle = make_golden_bundle(p2p=[])
    assert factory.repair_tests(bundle, SEMANTIC_FAILURE) is None
    note = json.loads((tmp_path / "notes.jsonl").read_text().splitlines()[-1])
    assert note["stage"] == "repair" and "no agreement" in note["reason"]


def test_ship_renders_from_validated_bundle(tmp_path, click_profile):
    import tomllib

    old = tmp_path / "run" / "click-intrange-step"
    old.mkdir(parents=True)
    (old / "task.toml").write_text('[task]\nname = "triadforge/click-intrange-step"\n')
    bundle = make_golden_bundle(p2p=["tests/test_basic.py::p"])
    bundle.metadata.update({"difficulty": "easy", "harbor_check": {"passed": False}})
    factory = object.__new__(LiveFactory)
    factory.ship_dir, factory.profile = tmp_path / "tasks", click_profile
    dest = factory.ship(old, bundle.slug, bundle)
    shipped = tomllib.loads((dest / "task.toml").read_text())
    assert dest.name == "click-intrange-step"
    assert shipped["task"]["name"] == "crosscheck/click-intrange-step"  # current packager, not the old copy
    assert "harbor_check" not in shipped["metadata"]  # retired gate
    assert shipped["metadata"]["difficulty"] == "easy"
    assert (dest / "solution" / "solution.patch").read_text() == bundle.solution_patch
    assert "harbor_check" in bundle.metadata  # the caller's bundle is not mutated


def test_quality_does_not_run_harbor_check(tmp_path, monkeypatch):
    import crosscheck.factory as fmod

    factory = object.__new__(LiveFactory)
    factory.models = {"solver_a": "anthropic/a", "solver_b": "openai/b"}
    factory.workdir, factory.run_dir, factory.profile, factory.llm = tmp_path, tmp_path, None, None
    factory._track = lambda *a, **k: None
    monkeypatch.setattr(fmod, "solver_gate", lambda *a, **k: GateResult("solver_panel", True, None,
                                                                         {"difficulty": "easy", "rewards": {}}))
    monkeypatch.setattr(fmod, "make_llm_judge", lambda *a, **k: None)
    monkeypatch.setattr(fmod, "lint_gate", lambda *a, **k: GateResult("harbor_lint", True, None, {}))
    monkeypatch.setattr(fmod, "write_task", lambda *a, **k: None)
    monkeypatch.setattr(fmod, "check_gate", lambda *a, **k: (_ for _ in ()).throw(AssertionError("check ran")),
                        raising=False)
    bundle = make_golden_bundle(p2p=[])
    gates = factory.quality(tmp_path / "click-x", bundle)
    assert [g.gate for g in gates] == ["harbor_lint", "solver_panel"]
    assert "harbor_check" not in bundle.metadata


def test_repair_refuses_leakage(tmp_path):
    factory = _bare_factory(tmp_path)
    leak = [GateResult("leakage", False, 12.0, {})]
    assert factory.repair_tests(make_golden_bundle(p2p=[]), leak) is None
    assert factory.calls["author"] == []
