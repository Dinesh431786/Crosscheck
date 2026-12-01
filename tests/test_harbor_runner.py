import json
from pathlib import Path

import pytest

from tests.conftest import make_golden_bundle
from triadforge.harbor_runner import parse_trial_results, run_harbor
from triadforge.package import write_task


def _trial(root: Path, name: str, reward):
    trial = root / "job-1" / name
    trial.mkdir(parents=True)
    verifier = None if reward is None else {"rewards": {"reward": reward}}
    (trial / "result.json").write_text(json.dumps({"trial_name": name, "verifier_result": verifier}))
    return trial


def test_parse_trial_results(tmp_path):
    _trial(tmp_path, "t1", 1.0)
    _trial(tmp_path, "t2", None)
    (tmp_path / "job-1" / "result.json").write_text(json.dumps({"id": "job", "stats": {}}))  # job-level, ignored
    results = sorted(parse_trial_results(tmp_path), key=lambda r: r[0].name)
    assert [(p.name, r) for p, r in results] == [("t1", 1.0), ("t2", None)]


@pytest.fixture(scope="module")
def golden_task(tmp_path_factory, request):
    from tests.conftest import ROOT
    from triadforge.profile import load_profile
    from triadforge.sandbox import Sandbox

    profile = load_profile(ROOT / "profiles" / "click.yaml")
    work = tmp_path_factory.mktemp("sandbox")
    base_runs = Sandbox(profile, work).run_tests(patch=None, test_files={}, runs=1)
    p2p = sorted(k for k, v in base_runs[0].items() if v == "passed")
    out = tmp_path_factory.mktemp("tasks")
    return {
        "good": write_task(make_golden_bundle(p2p), profile, out / "good"),
        "bad": write_task(make_golden_bundle(p2p, patch="diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n-a\n+b\n"),
                          profile, out / "bad"),
        "jobs": tmp_path_factory.mktemp("jobs"),
    }


@pytest.mark.harbor
def test_harbor_nop_zero(golden_task):
    run = run_harbor(golden_task["good"], "nop", golden_task["jobs"])
    assert run.rewards == [0.0]


@pytest.mark.harbor
def test_harbor_oracle_one(golden_task):
    run = run_harbor(golden_task["good"], "oracle", golden_task["jobs"])
    assert run.rewards == [1.0]


@pytest.mark.harbor
def test_harbor_oracle_fails_on_bad_patch(golden_task):
    run = run_harbor(golden_task["bad"], "oracle", golden_task["jobs"])
    assert run.rewards != [1.0]


def test_parse_agent_usage(tmp_path):
    from triadforge.harbor_runner import parse_agent_usage

    trial = tmp_path / "t1"
    trial.mkdir()
    (trial / "result.json").write_text(json.dumps({"trial_name": "t1", "agent_result": {
        "n_input_tokens": 26898, "n_output_tokens": 2720, "n_cache_tokens": 19355, "cost_usd": 0.09}}))
    assert parse_agent_usage(trial) == {"input_tokens": 26898, "output_tokens": 2720, "cache_tokens": 19355}
    assert parse_agent_usage(tmp_path / "missing") == {"input_tokens": 0, "output_tokens": 0, "cache_tokens": 0}
