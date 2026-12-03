import json

from tests.conftest import make_golden_bundle
from crosscheck.llm.client import LLMResponse
from crosscheck.stages.authoring import RoleOutput
from crosscheck.stages.consensus import Ctx, run_consensus

SPEC = make_golden_bundle(p2p=[]).spec
TF = "tests/test_tf_x.py"


def authored_tests(version: str) -> RoleOutput:
    return RoleOutput(patch="", test_files={TF: f"# tests {version}\n"})


def impl_v(version: str) -> RoleOutput:
    return RoleOutput(patch=f"impl {version}\n")


class FakeSandbox:
    """outcomes(patch, test_source) -> dict"""

    def __init__(self, outcomes):
        self.outcomes = outcomes
        self.last_logs = []

    def run_tests(self, *, patch, test_files, overlay=None, runs=1, extra_shell=""):
        return [self.outcomes(patch, test_files.get(TF, ""))]


class Arbiter:
    def __init__(self, verdicts):
        self.verdicts = list(verdicts)
        self.calls = 0

    def complete(self, **kwargs):
        self.calls += 1
        data = {"verdict": self.verdicts.pop(0), "explanation": "because"}
        return LLMResponse(json.dumps(data), data, 1, 1, 0.0, False)


class Roles:
    def __init__(self, outputs):
        self.outputs = {k: list(v) for k, v in outputs.items()}
        self.calls = []

    def __call__(self, role, spec, feedback=""):
        self.calls.append((role, feedback))
        return self.outputs[role].pop(0)


def _ctx(sandbox, llm, roles, revised=None):
    return Ctx(sandbox=sandbox, llm=llm, p2p=["tests/test_basic.py::p"], test_dir="tests",
               run_role=roles, revise=lambda spec, ruling: revised or spec)


def test_agree_first_round():
    def outcomes(patch, tests):
        if not patch:
            return {f"{TF}::test_r1": "failed", "tests/test_basic.py::p": "passed"}
        return {f"{TF}::test_r1": "passed", "tests/test_basic.py::p": "passed"}

    result = run_consensus(SPEC, impl_v("1"), authored_tests("1"), _ctx(FakeSandbox(outcomes), Arbiter([]), Roles({})))
    assert result.status == "agreed"
    assert result.rounds == 1 and result.rulings == []
    assert result.f2p == [f"{TF}::test_r1"]


def test_test_wrong_rerun_then_agree():
    def outcomes(patch, tests):
        good = "v2" in tests
        return {f"{TF}::test_r1": "passed" if (patch and good) else "failed", "tests/test_basic.py::p": "passed"}

    roles = Roles({"test_author": [authored_tests("v2")]})
    result = run_consensus(SPEC, impl_v("1"), authored_tests("v1"), _ctx(FakeSandbox(outcomes), Arbiter(["test_wrong"]), roles))
    assert result.status == "agreed"
    assert [r["verdict"] for r in result.rulings] == ["test_wrong"]
    assert result.rounds == 2
    assert roles.calls == [("test_author", "because")]


def test_drop_after_max_rounds():
    def outcomes(patch, tests):
        return {f"{TF}::test_r1": "failed", "tests/test_basic.py::p": "passed"}

    roles = Roles({"implementer": [impl_v("2"), impl_v("3")]})
    result = run_consensus(SPEC, impl_v("1"), authored_tests("1"),
                           _ctx(FakeSandbox(outcomes), Arbiter(["impl_wrong"] * 3), roles), max_rounds=3)
    assert result.status == "dropped"
    assert result.rounds == 3


def test_base_passing_tests_removed():
    def outcomes(patch, tests):
        if not patch:
            return {f"{TF}::test_r1": "passed", f"{TF}::test_r2": "failed", "tests/test_basic.py::p": "passed"}
        return {f"{TF}::test_r1": "passed", f"{TF}::test_r2": "passed", "tests/test_basic.py::p": "passed"}

    result = run_consensus(SPEC, impl_v("1"), authored_tests("1"), _ctx(FakeSandbox(outcomes), Arbiter([]), Roles({})))
    assert result.f2p == [f"{TF}::test_r2"]
    assert result.removed_base_passing == [f"{TF}::test_r1"]


def test_regression_goes_to_implementer_without_arbiter():
    def outcomes(patch, tests):
        broken = patch == "impl 1\n"
        return {f"{TF}::test_r1": "passed" if patch else "failed",
                "tests/test_basic.py::p": "failed" if broken else "passed"}

    arbiter = Arbiter([])
    roles = Roles({"implementer": [impl_v("2")]})
    result = run_consensus(SPEC, impl_v("1"), authored_tests("1"), _ctx(FakeSandbox(outcomes), arbiter, roles))
    assert result.status == "agreed"
    assert arbiter.calls == 0
    assert roles.calls[0][0] == "implementer"
    assert result.rulings[0]["verdict"] == "impl_wrong"


def test_spec_ambiguous_revises_and_reruns_both():
    revised = make_golden_bundle(p2p=[]).spec
    revised.title = "clarified"

    def outcomes(patch, tests):
        ok = patch == "impl 2\n" and "v2" in tests
        return {f"{TF}::test_r1": "passed" if ok else "failed", "tests/test_basic.py::p": "passed"}

    roles = Roles({"implementer": [impl_v("2")], "test_author": [authored_tests("v2")]})
    result = run_consensus(SPEC, impl_v("1"), authored_tests("v1"),
                           _ctx(FakeSandbox(outcomes), Arbiter(["spec_ambiguous"]), roles, revised=revised))
    assert result.status == "agreed"
    assert result.spec.title == "clarified"
    assert sorted(r for r, _ in roles.calls) == ["implementer", "test_author"]


def test_no_feature_tests_reruns_test_author_once_then_drops():
    def outcomes(patch, tests):
        return {"tests/test_basic.py::p": "passed"}

    roles = Roles({"test_author": [authored_tests("2")]})
    result = run_consensus(SPEC, impl_v("1"), authored_tests("1"), _ctx(FakeSandbox(outcomes), Arbiter([]), roles))
    assert result.status == "dropped"
    assert [r for r, _ in roles.calls] == ["test_author"]


def test_consensus_applies_f2p_filter():
    """Type-check entries of the hidden test file are not scored (zod design Z3): a failing one must neither
    become fail-to-pass nor block agreement."""
    typecheck = f"{TF}::zod:typecheck::r1 types"

    def outcomes(patch, tests):
        runtime = "passed" if patch else "failed"
        return {f"{TF}::zod::r1": runtime, typecheck: "failed", "tests/test_basic.py::p": "passed"}

    ctx = _ctx(FakeSandbox(outcomes), Arbiter([]), Roles({}))
    ctx.f2p_filter = lambda ids: [i for i in ids if ":typecheck::" not in i]
    result = run_consensus(SPEC, impl_v("1"), authored_tests("1"), ctx)
    assert result.status == "agreed" and result.f2p == [f"{TF}::zod::r1"]
