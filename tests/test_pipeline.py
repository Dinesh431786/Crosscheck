import json

import pytest

from tests.conftest import make_golden_bundle
from crosscheck.diversity import DiversityMatrix
from crosscheck.llm.client import BudgetExceeded, LLMOutputError
from crosscheck.models import FeatureCard, GateResult, Seed
from crosscheck.pipeline import Manifest, generate
from crosscheck.stages.authoring import RoleOutput
from crosscheck.stages.consensus import ConsensusResult
from crosscheck.stages.novelty import NoveltyVerdict

CATS = ["param_type", "param_attribute", "parsing_rule", "help_output", "env_config", "error_reporting",
        "introspection", "interaction"]


def make_repaired(bundle):
    from crosscheck.models import TaskBundle

    return TaskBundle(bundle.slug, bundle.card, bundle.spec, bundle.solution_patch, bundle.test_files, bundle.f2p,
                      bundle.p2p, {**bundle.metadata, "test_repairs": 1})


class FakeFactory:
    def __init__(self, n=8, fail_consensus=(), fail_mutation=(), spec_error=(), budget_at=None, similar=(),
                 cheat_share=None, repairable=(), crash=()):
        self.seeds_list = [Seed(f"s{i}", "issue", f"t{i}", "b", None, i) for i in range(n)]
        self.cheat_share, self.repairable, self.crash = dict(cheat_share or {}), set(repairable), set(crash)
        self.fail_consensus, self.fail_mutation = set(fail_consensus), set(fail_mutation)
        self.spec_error, self.budget_at, self.similar = set(spec_error), budget_at, list(similar)
        self.calls: dict[str, int] = {}
        self.spent = 0

    def _hit(self, name):
        self.calls[name] = self.calls.get(name, 0) + 1

    def seeds(self):
        self._hit("seeds")
        return self.seeds_list

    def baseline_p2p(self):
        self._hit("baseline")
        return ["tests/test_basic.py::p"]

    def novelty(self, seed):
        self._hit("novelty")
        return NoveltyVerdict(True, [], [f"X{seed.issue_number}"])

    def card(self, seed):
        self._hit("card")
        i = seed.issue_number
        return FeatureCard(f"card-{seed.seed_id}", seed.seed_id, seed.title, "s", CATS[i % 8],
                           frozenset({f"m{i}"}), frozenset(), "S")

    def spec(self, card, seed):
        self._hit("spec")
        if seed.seed_id in self.spec_error:
            raise LLMOutputError("bad json")
        if self.budget_at is not None and self.calls["spec"] > self.budget_at:
            raise BudgetExceeded("cap")
        spec = make_golden_bundle(p2p=[]).spec
        spec.slug = f"feat-{seed.issue_number}"
        return spec

    def author(self, role, spec, feedback=""):
        self._hit(f"author:{role}")
        if role == "implementer":
            return RoleOutput(patch=f"impl {spec.slug}\n")
        return RoleOutput(patch="", test_files={f"tests/test_tf_{spec.slug}.py": "def test_r1(): pass\n"})

    def consensus(self, spec, impl, tests):
        self._hit("consensus")
        slug_num = int(spec.slug.split("-")[1])
        if f"s{slug_num}" in self.fail_consensus:
            return ConsensusResult("dropped", 3, [], spec, impl.patch, tests.test_files, [], [], reason="disagree")
        return ConsensusResult("agreed", 1, [], spec, impl.patch, tests.test_files,
                               [f"tests/test_tf_{spec.slug}.py::test_r1"], [])

    def gates(self, bundle):
        self._hit("gates")
        if bundle.card.seed_id in self.crash:
            raise RuntimeError("sandbox run failed (125): docker daemon went away")
        failed = bundle.card.seed_id in self.fail_mutation
        gates = [GateResult("mutation", not failed, 0.5 if failed else 0.9, {}), GateResult("leakage", True, 0.0, {})]
        share = self.cheat_share.get(bundle.card.seed_id)
        if share is not None:
            if bundle.metadata.get("test_repairs"):
                share = 0.2  # stronger tests: the example-only cheat now fails most of them
            # recorded the way the old rule did: only a cheat that passes everything fails the gate
            gates.append(GateResult("overfit_probe", share < 1.0, share, {"cheat_passed": 9, "f2p": 10}))
        return gates

    def repair_tests(self, bundle, failures):
        self._hit("repair")
        if bundle.card.seed_id not in self.repairable:
            return None
        return make_repaired(bundle)

    def package(self, bundle):
        self._hit("package")
        return f"/tasks/click-{bundle.slug}"

    def harbor_matrix(self, task_dir):
        self._hit("harbor")
        return {"nop": [0.0, 0.0, 0.0], "oracle": [1.0, 1.0, 1.0]}

    def quality(self, task_dir, bundle):
        self._hit("quality")
        return [GateResult("harbor_lint", True, None, {}), GateResult("solver_panel", True, None, {"difficulty": "medium"})]

    def diversity(self, bundles):
        self._hit("diversity")
        return DiversityMatrix(too_similar=list(self.similar))

    def ship(self, task_dir, slug, bundle):
        self._hit("ship")
        assert bundle.slug == slug  # shipping re-renders from the validated bundle
        return task_dir

    def cost(self):
        return {"anthropic": 1.0, "azure": 0.5}


def test_funnel_counts(tmp_path):
    factory = FakeFactory(fail_consensus={"s1", "s2"}, fail_mutation={"s3"})
    summary = generate(factory, tmp_path, n_candidates=8, n_ship=8)
    assert len(summary.shipped) == 5
    assert summary.dropped["s1"].startswith("consensus")
    assert summary.dropped["s3"].startswith("gates")
    assert summary.funnel["selected"] == 8 and summary.funnel["shipped"] == 5
    assert json.loads((tmp_path / "summary.json").read_text())["funnel"]["shipped"] == 5


FULL_FUNNEL = {"seeds": 8, "novel": 8, "selected": 8, "spec": 7, "consensus_agreed": 6, "gates_passed": 5,
               "harbor_validated": 5, "quality_passed": 5, "shipped": 5}


def test_funnel_is_read_from_the_run_record(tmp_path):
    def factory():
        return FakeFactory(fail_consensus={"s1"}, fail_mutation={"s3"}, spec_error={"s4"})

    first = generate(factory(), tmp_path, n_candidates=8, n_ship=8)
    assert first.funnel == FULL_FUNNEL
    resumed = generate(factory(), tmp_path, n_candidates=8, n_ship=8)  # nothing left to do
    assert resumed.funnel == FULL_FUNNEL  # candidates dropped in the first invocation are still counted


def test_one_broken_candidate_does_not_stop_the_factory(tmp_path):
    summary = generate(FakeFactory(crash={"s2"}), tmp_path, n_candidates=8, n_ship=8)
    assert summary.status == "complete" and len(summary.shipped) == 7
    assert summary.dropped["s2"] == "error: RuntimeError: sandbox run failed (125): docker daemon went away"


def test_ship_limit_respected(tmp_path):
    summary = generate(FakeFactory(), tmp_path, n_candidates=8, n_ship=5)
    assert len(summary.shipped) == 5


def test_resume_skips_done_stages(tmp_path):
    generate(FakeFactory(), tmp_path, n_candidates=4, n_ship=4)
    second = FakeFactory()
    summary = generate(second, tmp_path, n_candidates=4, n_ship=4)
    assert len(summary.shipped) == 4
    for stage in ("novelty", "card", "spec", "author:implementer", "consensus", "gates", "harbor"):
        assert second.calls.get(stage, 0) == 0, stage


def test_budget_stop_keeps_partial_results(tmp_path):
    summary = generate(FakeFactory(budget_at=3), tmp_path, n_candidates=8, n_ship=8)
    assert summary.status == "budget_stop"
    assert len(summary.shipped) == 3
    assert (tmp_path / "summary.json").exists()


def test_llm_error_drops_candidate_not_run(tmp_path):
    summary = generate(FakeFactory(spec_error={"s4"}), tmp_path, n_candidates=8, n_ship=8)
    assert summary.dropped["s4"].startswith("spec")
    assert len(summary.shipped) == 7


def test_top_up_replaces_dropped_candidates(tmp_path):
    factory = FakeFactory(n=10, fail_consensus={"s0", "s1"})
    summary = generate(factory, tmp_path, n_candidates=5, n_ship=5)
    assert len(summary.shipped) == 5
    assert summary.funnel["selected"] == 7
    assert Manifest(tmp_path).done("_run", "selection:2")


def test_top_up_stops_when_cards_run_out(tmp_path):
    factory = FakeFactory(n=6, fail_consensus={"s0", "s1", "s2"})
    summary = generate(factory, tmp_path, n_candidates=5, n_ship=5)
    assert len(summary.shipped) == 3
    assert summary.funnel["selected"] == 6


def test_top_up_resumes_without_reselecting(tmp_path):
    generate(FakeFactory(n=10, fail_consensus={"s0", "s1"}), tmp_path, n_candidates=5, n_ship=5)
    again = FakeFactory(n=10, fail_consensus={"s0", "s1"})
    summary = generate(again, tmp_path, n_candidates=5, n_ship=5)
    assert len(summary.shipped) == 5 and again.calls.get("spec", 0) == 0


def test_too_similar_pair_drops_one(tmp_path):
    factory = FakeFactory(similar=[("feat-0", "feat-1")])
    summary = generate(factory, tmp_path, n_candidates=8, n_ship=8)
    assert len(summary.shipped) == 7
    assert any(reason.startswith("diversity") for reason in summary.dropped.values())


def test_manifest_records_append_only(tmp_path):
    manifest = Manifest(tmp_path)
    manifest.record("c1", "spec", {"a": 1})
    assert manifest.done("c1", "spec") and manifest.get("c1", "spec") == {"a": 1}
    assert not Manifest(tmp_path).done("c1", "card")
    lines = (tmp_path / "manifest.jsonl").read_text().splitlines()
    assert json.loads(lines[0])["stage"] == "spec"


def test_example_only_cheat_above_half_fails_and_is_repaired(tmp_path):
    factory = FakeFactory(n=2, cheat_share={"s0": 0.9}, repairable={"s0"})
    summary = generate(factory, tmp_path, n_candidates=2, n_ship=2)
    m = Manifest(tmp_path)
    assert factory.calls["repair"] == 1
    assert m.done("s0", "gates:1") and m.done("s0", "validated:1") and not m.done("s0", "validated")
    assert len(summary.shipped) == 2


def test_example_only_cheat_above_half_drops_when_repair_fails(tmp_path):
    summary = generate(FakeFactory(n=2, cheat_share={"s0": 0.9}), tmp_path, n_candidates=2, n_ship=2)
    assert summary.dropped["s0"] == "gates: overfit_probe failed"


def test_tightened_rule_reopens_a_validated_task_on_resume(tmp_path, monkeypatch):
    import crosscheck.pipeline as pipeline

    monkeypatch.setattr(pipeline, "MAX_CHEAT_SHARE", 1.0)  # the old rule: only a perfect cheat fails
    generate(FakeFactory(n=2, cheat_share={"s0": 0.9}, repairable={"s0"}), tmp_path, n_candidates=2, n_ship=2)
    assert Manifest(tmp_path).done("s0", "validated")
    monkeypatch.setattr(pipeline, "MAX_CHEAT_SHARE", 0.5)
    again = FakeFactory(n=2, cheat_share={"s0": 0.9}, repairable={"s0"})
    summary = generate(again, tmp_path, n_candidates=2, n_ship=2)
    assert again.calls.get("repair") == 1 and again.calls.get("spec", 0) == 0  # only the repair path re-runs
    assert Manifest(tmp_path).done("s0", "validated:1")
    assert len(summary.shipped) == 2 and again.calls.get("consensus", 0) == 0

