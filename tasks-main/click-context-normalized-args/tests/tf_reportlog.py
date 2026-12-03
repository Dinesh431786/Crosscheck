"""Minimal pytest plugin: write one JSON line per test outcome (standard library only).

Load with ``-p tf_reportlog`` (this file's directory on PYTHONPATH). Output path comes
from $TF_REPORT (default /logs/verifier/outcomes.jsonl). Outcomes: passed, failed,
error (setup/teardown/collection failure), skipped.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

_records: dict[str, str] = {}


def pytest_configure(config):
    # A feature-test file that fails to import must not abort the run:
    # regression tests in other files still have to execute and be scored.
    config.option.continue_on_collection_errors = True


def pytest_runtest_logreport(report):
    nodeid = report.nodeid
    if report.when == "setup":
        if report.failed:
            _records[nodeid] = "error"
        elif report.skipped:
            _records[nodeid] = "skipped"
    elif report.when == "call":
        if report.passed:
            _records[nodeid] = "passed"
        elif report.skipped:
            _records[nodeid] = "skipped"
        else:
            _records[nodeid] = "failed"
    elif report.when == "teardown" and report.failed and _records.get(nodeid) == "passed":
        _records[nodeid] = "error"


def pytest_collectreport(report):
    if report.failed:
        _records[report.nodeid] = "error"


def pytest_sessionfinish(session, exitstatus):
    path = Path(os.environ.get("TF_REPORT", "/logs/verifier/outcomes.jsonl"))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for nodeid, outcome in _records.items():
            fh.write(json.dumps({"nodeid": nodeid, "outcome": outcome}) + "\n")
