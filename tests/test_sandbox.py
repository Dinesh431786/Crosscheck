import pytest

from tests.conftest import GOLDEN, GOLDEN_F2P
from triadforge.adapters import get_adapter

GOLDEN_TESTS = {"tests/test_tf_intrange_step.py": (GOLDEN / "test_tf_intrange_step.py").read_text(encoding="utf-8")}


def test_pytest_adapter_command():
    adapter = get_adapter("pytest")
    cmd = adapter.test_command("tests")
    assert "-p tf_reportlog" in cmd and cmd.endswith('"/app/tests"')
    assert set(adapter.support_files()) == {"compute_reward.py", "tf_reportlog.py"}


@pytest.fixture(scope="module")
def sandbox(tmp_path_factory):
    from tests.conftest import ROOT
    from triadforge.profile import load_profile
    from triadforge.sandbox import Sandbox

    return Sandbox(load_profile(ROOT / "profiles" / "click.yaml"), tmp_path_factory.mktemp("sb"))


@pytest.mark.docker
def test_golden_oracle_outcomes(sandbox):
    patch = (GOLDEN / "solution.patch").read_text(encoding="utf-8")
    outcomes = sandbox.run_tests(patch=patch, test_files=GOLDEN_TESTS)[0]
    assert all(outcomes.get(t) == "passed" for t in GOLDEN_F2P)
    others = [k for k, v in outcomes.items() if v == "passed" and k not in GOLDEN_F2P]
    assert len(others) >= 575
    assert [k for k, v in outcomes.items() if v in {"failed", "error"}] == []


@pytest.mark.docker
def test_golden_nop_outcomes(sandbox):
    outcomes = sandbox.run_tests(patch=None, test_files=GOLDEN_TESTS)[0]
    assert all(outcomes.get(t) != "passed" for t in GOLDEN_F2P)
    assert sandbox.last_logs and sandbox.last_logs[-1].name == "pytest.log" and sandbox.last_logs[-1].exists()


@pytest.mark.docker
def test_tampered_tests_still_checked(sandbox):
    clean = sandbox.run_tests(patch=None, test_files={})[0]
    tampered = sandbox.run_tests(patch=None, test_files={}, extra_shell="rm -rf /app/tests/test_options.py")[0]
    option_tests = [k for k, v in clean.items() if k.startswith("tests/test_options.py::") and v == "passed"]
    assert option_tests
    assert all(tampered.get(t) == "passed" for t in option_tests)


@pytest.mark.docker
def test_overlay_replaces_file(sandbox):
    patch = (GOLDEN / "solution.patch").read_text(encoding="utf-8")
    broken = "raise RuntimeError('mutant')\n"
    outcomes = sandbox.run_tests(patch=patch, test_files=GOLDEN_TESTS, overlay={"src/click/types.py": broken})[0]
    assert outcomes.get(GOLDEN_F2P[0]) != "passed"


def test_pytest_adapter_select_command():
    cmd = get_adapter("pytest").select_command(["tests/test_a.py", "tests/test_b.py"])
    assert '"/app/tests/test_a.py" "/app/tests/test_b.py"' in cmd and "-p tf_reportlog" in cmd


@pytest.mark.docker
def test_select_runs_only_feature_tests(sandbox):
    patch = (GOLDEN / "solution.patch").read_text(encoding="utf-8")
    outcomes = sandbox.run_tests(patch=patch, test_files=GOLDEN_TESTS, select=list(GOLDEN_TESTS))[0]
    assert sorted(outcomes) == sorted(GOLDEN_F2P)
    assert set(outcomes.values()) == {"passed"}
