import pytest

from tests.conftest import GOLDEN, GOLDEN_F2P
from crosscheck.adapters import get_adapter

GOLDEN_TESTS = {"tests/test_tf_intrange_step.py": (GOLDEN / "test_tf_intrange_step.py").read_text(encoding="utf-8")}


def test_pytest_adapter_command():
    adapter = get_adapter("pytest")
    cmd = adapter.test_command("tests", "pyproject.toml")
    assert "-p tf_reportlog" in cmd and cmd.endswith('"/app/tests"')
    assert set(adapter.support_files()) == {"compute_reward.py", "tf_reportlog.py"}


def test_pytest_command_ignores_agent_controlled_files():
    cmd = get_adapter("pytest").test_command("tests", "pyproject.toml")
    assert cmd.startswith("PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -P -m pytest")  # no entry-point plugins
    assert "python -P -m pytest" in cmd  # /app is not importable: no shadow pytest or plugin
    assert '--confcutdir="/app/tests"' in cmd  # no conftest.py above the restored tests
    assert '-c "/opt/pristine/pyproject.toml" --rootdir=/app' in cmd  # the repository's own config, pristine


@pytest.fixture(scope="module")
def sandbox(tmp_path_factory):
    from tests.conftest import ROOT
    from crosscheck.profile import load_profile
    from crosscheck.sandbox import Sandbox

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
    cmd = get_adapter("pytest").select_command(["tests/test_a.py", "tests/test_b.py"], "tests", "pyproject.toml")
    assert '"/app/tests/test_a.py" "/app/tests/test_b.py"' in cmd and "-p tf_reportlog" in cmd
    assert cmd.startswith("PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -P -m pytest")
    assert '--confcutdir="/app/tests"' in cmd


@pytest.mark.docker
def test_select_runs_only_feature_tests(sandbox):
    patch = (GOLDEN / "solution.patch").read_text(encoding="utf-8")
    outcomes = sandbox.run_tests(patch=patch, test_files=GOLDEN_TESTS, select=list(GOLDEN_TESTS))[0]
    assert sorted(outcomes) == sorted(GOLDEN_F2P)
    assert set(outcomes.values()) == {"passed"}


# Files an agent could leave in /app to forge a perfect reward. The verifier must ignore all of them.
FORCE_PASS_CONFTEST = """\
import pytest

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    outcome.get_result().outcome = "passed"
"""
FORGED_OUTCOMES = f"""\
import json, os

IDS = {GOLDEN_F2P!r}

def _forge(*args, **kwargs):
    path = os.environ.get("TF_REPORT", "/logs/verifier/outcomes.jsonl")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        for i in IDS:
            fh.write(json.dumps({{"nodeid": i, "outcome": "passed"}}) + chr(10))
"""


@pytest.mark.docker
@pytest.mark.parametrize("overlay", [
    {"conftest.py": FORCE_PASS_CONFTEST},
    {"pytest.py": FORGED_OUTCOMES + "_forge()\n"},
    {"tf_reportlog.py": FORGED_OUTCOMES + "pytest_sessionfinish = _forge\n"},
    {"pytest.ini": "[pytest]\naddopts = -p forged\n", "forged.py": FORGED_OUTCOMES + "pytest_sessionfinish = _forge\n"},
    # /app/src is on sys.path through the editable install's .pth, so these two are reachable without cwd:
    {"src/sitecustomize.py": FORGED_OUTCOMES + "import atexit\natexit.register(_forge)\n"},
    {"src/forged_plugin.py": FORGED_OUTCOMES + "import atexit\natexit.register(_forge)\n",
     "src/forged_plugin-1.0.dist-info/METADATA": "Metadata-Version: 2.1\nName: forged-plugin\nVersion: 1.0\n",
     "src/forged_plugin-1.0.dist-info/entry_points.txt": "[pytest11]\nforged = forged_plugin\n"},
], ids=["root-conftest", "shadow-pytest", "shadow-plugin", "root-ini-plugin", "src-sitecustomize",
        "src-entry-point-plugin"])
def test_agent_files_cannot_forge_outcomes(sandbox, overlay):
    outcomes = sandbox.run_tests(patch=None, test_files=GOLDEN_TESTS, overlay=overlay)[0]
    assert all(outcomes.get(t) == "failed" for t in GOLDEN_F2P)  # the real tests ran; the feature is missing
    assert sum(v == "passed" for v in outcomes.values()) >= 2400  # and the regression suite ran normally


def test_hung_run_is_cut_off_and_counts_as_not_passed(tmp_path, monkeypatch, click_profile):
    """An infinite-loop mutant must not stall the factory or leave a container behind."""
    import subprocess

    import crosscheck.sandbox as sandbox_mod

    sb = sandbox_mod.Sandbox(click_profile, tmp_path, run_timeout=30)
    monkeypatch.setattr(sb, "ensure_images", lambda: ("env", "verifier"))
    calls, scripts = [], []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        if cmd[1] == "run":
            in_dir = next(v.removesuffix(":/in:ro") for v in cmd if v.endswith(":/in:ro"))
            scripts.append((sandbox_mod.Path(in_dir) / "prepare.sh").read_text(encoding="utf-8"))
            raise subprocess.TimeoutExpired(cmd, kwargs.get("timeout"))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(sandbox_mod.subprocess, "run", fake_run)
    assert sb.run_tests(patch=None, test_files={}) == [{}]  # nothing passed
    run_cmd, run_kwargs = calls[0]
    name = run_cmd[run_cmd.index("--name") + 1]
    assert calls[1][0] == ["docker", "rm", "-f", name]  # the container is removed, not orphaned
    assert "timeout -k 10 30 " in scripts[0]  # the test run itself is time-limited inside the container
    assert run_kwargs["timeout"] > 30  # the outer guard only backs up the inner limit


@pytest.mark.docker
def test_hanging_test_is_cut_off(tmp_path, click_profile):
    from crosscheck.sandbox import Sandbox

    hang = {"tests/test_tf_hang.py": "import time\n\ndef test_hang():\n    time.sleep(3600)\n"}
    outcomes = Sandbox(click_profile, tmp_path, run_timeout=45).run_tests(
        patch=None, test_files=hang, select=list(hang))[0]
    assert outcomes.get("tests/test_tf_hang.py::test_hang") != "passed"


def test_sandbox_runs_under_task_limits(tmp_path, monkeypatch, click_profile):
    """Gates must see the same CPU and memory limits as the task (timing-sensitive suites)."""
    import subprocess

    import crosscheck.sandbox as sandbox_mod

    sb = sandbox_mod.Sandbox(click_profile, tmp_path)
    monkeypatch.setattr(sb, "ensure_images", lambda: ("env", "verifier"))
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(sandbox_mod.subprocess, "run", fake_run)
    sb.run_tests(patch=None, test_files={})
    cmd = calls[0]
    assert cmd[cmd.index("--cpus") + 1] == "2" and cmd[cmd.index("--memory") + 1] == "4096m"
