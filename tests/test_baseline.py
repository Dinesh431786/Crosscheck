import json

import pytest
from typer.testing import CliRunner

from crosscheck.stages.baseline import BaselineReport, classify_runs


def test_classify_stable():
    report = classify_runs([{"a": "passed"}] * 3)
    assert report.p2p == ["a"]
    assert report.all_passed is True


def test_classify_flaky():
    report = classify_runs([{"a": "passed"}, {"a": "failed"}, {"a": "passed"}])
    assert report.flaky == ["a"]
    assert report.p2p == []
    assert report.all_passed is False


def test_classify_failure():
    report = classify_runs([{"a": "failed", "b": "passed"}] * 3)
    assert report.failures == ["a"]
    assert report.p2p == ["b"]
    assert report.all_passed is False


def test_skipped_everywhere_is_in_no_list():
    report = classify_runs([{"s": "skipped", "a": "passed"}] * 3)
    assert "s" not in report.p2p + report.flaky + report.failures
    assert report.all_passed is True


def test_missing_in_one_run_is_flaky():
    report = classify_runs([{"a": "passed"}, {}, {"a": "passed"}])
    assert report.flaky == ["a"]


def test_report_round_trips_json(tmp_path):
    report = classify_runs([{"a": "passed"}] * 3)
    path = tmp_path / "baseline.json"
    report.save(path)
    assert BaselineReport.load(path) == report
    assert json.loads(path.read_text())["p2p"] == ["a"]


@pytest.mark.docker
def test_click_baseline_all_pass(tmp_path, click_profile):
    from crosscheck.sandbox import Sandbox
    from crosscheck.stages.baseline import run_baseline

    report = run_baseline(Sandbox(click_profile, tmp_path), runs=3)
    assert report.all_passed is True
    assert len(report.p2p) >= 575
    assert report.flaky == []


def test_unstable_excluded_when_allowed():
    runs = [{"a": "passed", "f": "passed"}, {"a": "passed", "f": "failed"}, {"a": "passed", "f": "passed"}]
    report = classify_runs(runs, exclude_unstable=True)
    assert report.p2p == ["a"] and report.excluded == ["f"] and report.flaky == []
    assert report.all_passed is True
    strict = classify_runs(runs)
    assert strict.flaky == ["f"] and strict.excluded == [] and strict.all_passed is False
