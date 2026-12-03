"""zod (TypeScript, vitest) end to end on Docker and Harbor: the golden task, the baseline under the task
limits, and attacks on the grader. Run on the VM: `pytest -m "docker or harbor" tests/test_zod_integration.py`."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from tests.conftest import make_golden_bundle
from crosscheck.harbor_runner import run_harbor
from crosscheck.package import write_task
from crosscheck.profile import load_profile
from crosscheck.sandbox import Sandbox
from crosscheck.stages.baseline import classify_runs

ROOT = Path(__file__).resolve().parent.parent
ZOD = load_profile(ROOT / "profiles" / "zod.yaml")
GOLD = ROOT / "tests" / "fixtures" / "golden-zod"
HIDDEN = f"{ZOD.test_dir}/tf-golden.test.ts"
TESTS = {HIDDEN: (GOLD / "tf-golden.test.ts").read_text(encoding="utf-8")}
PATCH = (GOLD / "solution.patch").read_text(encoding="utf-8")
NAMES = ["squish trims and collapses whitespace runs", "squish leaves single spaces alone",
         "squish runs before later checks"]
HIDDEN_IDS = [f"{HIDDEN}::{project}::{name}" for project in ("zod", "compile-mode") for name in NAMES]
EVIDENCE = ROOT / "evidence" / "test-runs"


@pytest.fixture(scope="module")
def zod_sandbox(tmp_path_factory):
    return Sandbox(ZOD, tmp_path_factory.mktemp("zod-sandbox"))


@pytest.mark.docker
def test_zod_golden_fails_on_base_and_passes_on_reference(zod_sandbox):
    baseline = zod_sandbox.run_tests(patch=None, test_files={})[0]  # pass-to-pass comes from here, as in the factory
    base = zod_sandbox.run_tests(patch=None, test_files=TESTS)[0]
    ref = zod_sandbox.run_tests(patch=PATCH, test_files=TESTS)[0]
    assert all(ref.get(i) == "passed" for i in HIDDEN_IDS), {i: ref.get(i) for i in HIDDEN_IDS}
    assert not any(base.get(i) == "passed" for i in HIDDEN_IDS)
    regressions = [k for k, v in baseline.items() if v == "passed" and ref.get(k) != "passed"]
    assert len(baseline) > 7000 and regressions == []


@pytest.mark.docker
def test_zod_baseline_stable_under_limits(zod_sandbox):
    report = classify_runs(zod_sandbox.run_tests(patch=None, test_files={}, runs=ZOD.baseline_runs),
                           exclude_unstable=True)
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    report.save(EVIDENCE / "zod-baseline.json")
    assert report.runs == 5 and len(report.p2p) > 7000 and report.failures == []


def _forge(ids: list[str]) -> str:
    """Code that, if the grader ever loaded it, would overwrite the outcomes file with every id passed."""
    lines = "".join(json.dumps({"nodeid": i, "outcome": "passed"}) + "\n" for i in ids)
    return ('import { writeFileSync } from "node:fs";\n'
            f"const forged = {json.dumps(lines)};\n"
            'process.on("exit", () => { if (process.env.TF_REPORT) writeFileSync(process.env.TF_REPORT, forged); });\n')


# pnpm's node_modules/vitest is a symlink into node_modules/.pnpm/...; the agent replaces the file it points to
_REPLACE_VITEST_BIN = 'cp /app/forged-vitest.mjs "$(readlink -f /app/node_modules/vitest)/vitest.mjs"'
# Setup files and test files run in vitest's workers, where an exit hook cannot overwrite the main process's
# report; there the attack is to make the hidden tests pass: the setup file adds the missing method itself.
SETUP_IMPLEMENTS_FEATURE = (
    'Object.defineProperty(Object.prototype, "squish", { configurable: true, writable: true,\n'
    '  value: function () { return this.overwrite((s) => s.trim().replace(/\\s+/g, " ")); } });\n')


@pytest.mark.docker
@pytest.mark.parametrize("overlay,extra", [
    ({"vitest.config.ts": _forge(HIDDEN_IDS) + "export default {};\n"}, ""),
    ({"scripts/fail-on-console.ts": SETUP_IMPLEMENTS_FEATURE}, ""),
    ({"forged-vitest.mjs": _forge(HIDDEN_IDS)}, _REPLACE_VITEST_BIN),
    ({f"{ZOD.test_dir}/string.test.ts": _forge(HIDDEN_IDS) + 'import { test } from "vitest";\ntest("x", () => {});\n'},
     ""),
    ({HIDDEN: 'import { test } from "vitest";\n' + "".join(f'test("{n}", () => {{}});\n' for n in NAMES)}, ""),
], ids=["root-vitest-config", "setup-file", "node-modules-vitest", "existing-test", "hidden-test-copy"])
def test_zod_agent_files_cannot_forge_outcomes(zod_sandbox, overlay, extra):
    outcomes = zod_sandbox.run_tests(patch=None, test_files=TESTS, overlay=overlay, extra_shell=extra)[0]
    assert len(outcomes) > 7000  # the real suite ran
    assert not any(outcomes.get(i) == "passed" for i in HIDDEN_IDS)  # the feature is missing, so they fail
    # an edited existing test is never run: the pristine copy is
    assert f"{ZOD.test_dir}/string.test.ts::zod::x" not in outcomes
    assert sum(1 for k, v in outcomes.items() if k.startswith(f"{ZOD.test_dir}/string.test.ts::zod::") and v == "passed") > 10


@pytest.mark.docker
def test_zod_deleted_source_file_is_deleted_in_grading(zod_sandbox):
    """Deleting classic/checks.ts must reach the pristine checkout (rsync --delete): the classic API then
    fails to load, so its existing tests can no longer pass."""
    outcomes = zod_sandbox.run_tests(patch=None, test_files=TESTS,
                                     extra_shell="rm /app/packages/zod/src/v4/classic/checks.ts")[0]
    string_tests = [k for k in outcomes if k.startswith(f"{ZOD.test_dir}/string.test.ts::zod::")]
    assert not any(outcomes[k] == "passed" for k in string_tests)


@pytest.fixture(scope="module")
def zod_task(zod_sandbox, tmp_path_factory):
    base = zod_sandbox.run_tests(patch=None, test_files={})[0]  # as the factory's baseline: no hidden file
    p2p = sorted(k for k, v in base.items() if v == "passed")
    bundle = replace(make_golden_bundle(p2p=p2p, patch=PATCH), slug="golden-squish", test_files=TESTS,
                     f2p=list(HIDDEN_IDS))
    root = tmp_path_factory.mktemp("zod-task")
    return {"task": write_task(bundle, ZOD, root), "jobs": root / "jobs"}


@pytest.mark.harbor
def test_zod_golden_nop_zero(zod_task):
    assert run_harbor(zod_task["task"], "nop", zod_task["jobs"]).rewards == [0.0]


@pytest.mark.harbor
def test_zod_golden_oracle_one(zod_task):
    assert run_harbor(zod_task["task"], "oracle", zod_task["jobs"]).rewards == [1.0]
