import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

TEMPLATES = Path(__file__).resolve().parents[1] / "src" / "triadforge" / "templates" / "tests"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, TEMPLATES / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cr = _load("compute_reward")


def test_all_pass():
    assert cr.compute_reward({"a": "passed", "b": "passed", "p": "passed"}, ["a", "b"], ["p"])["reward"] == 1.0


def test_regression_failure_zeroes():
    result = cr.compute_reward({"a": "passed", "p": "failed"}, ["a"], ["p"])
    assert result["reward"] == 0.0
    assert result["p2p_failed"] == ["p"]


def test_partial():
    assert cr.compute_reward({"a": "passed", "b": "failed", "p": "passed"}, ["a", "b"], ["p"])["reward"] == 0.5


def test_missing_f2p_counts_failed():
    assert cr.compute_reward({"p": "passed"}, ["a"], ["p"])["reward"] == 0.0


def test_skipped_p2p_counts_failed():
    assert cr.compute_reward({"a": "passed", "p": "skipped"}, ["a"], ["p"])["reward"] == 0.0


def test_empty_f2p_rejected():
    with pytest.raises(ValueError):
        cr.compute_reward({}, [], ["p"])


def test_main_writes_reward_files(tmp_path):
    outcomes = tmp_path / "outcomes.jsonl"
    outcomes.write_text(
        json.dumps({"nodeid": "a", "outcome": "passed"}) + "\n" + json.dumps({"nodeid": "p", "outcome": "passed"}) + "\n",
        encoding="utf-8",
    )
    (tmp_path / "f2p.json").write_text('["a"]', encoding="utf-8")
    (tmp_path / "p2p.json").write_text('["p"]', encoding="utf-8")
    out = tmp_path / "out"
    assert cr.main([str(outcomes), str(tmp_path / "f2p.json"), str(tmp_path / "p2p.json"), str(out)]) == 0
    assert (out / "reward.txt").read_text().strip() == "1.0"
    assert json.loads((out / "reward_details.json").read_text())["f2p_passed"] == 1


def test_plugin_writes_jsonl(tmp_path):
    (tmp_path / "test_a.py").write_text("def test_pass():\n    pass\n\ndef test_fail():\n    assert False\n")
    (tmp_path / "test_b.py").write_text("import does_not_exist_xyz\n\ndef test_never():\n    pass\n")
    report = tmp_path / "outcomes.jsonl"
    env = {**os.environ, "PYTHONPATH": str(TEMPLATES), "TF_REPORT": str(report)}
    subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "tf_reportlog", "-q", "-p", "no:cacheprovider", str(tmp_path)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
    )
    outcomes = cr.load_outcomes(report)
    assert outcomes["test_a.py::test_pass"] == "passed"
    assert outcomes["test_a.py::test_fail"] == "failed"
    assert outcomes["test_b.py"] == "error"
