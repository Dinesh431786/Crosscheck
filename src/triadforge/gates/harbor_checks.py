"""Harbor's own quality bar: `harbor lint` (static) and `harbor check` (11-criterion LLM rubric)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from triadforge.harbor_runner import parse_trial_results
from triadforge.models import GateResult


def lint_gate(task_dir: Path) -> GateResult:
    from harbor.lint.task import lint_task

    findings = [f"{f.rule}: {f.message}" for f in lint_task(Path(task_dir))]
    return GateResult("harbor_lint", not findings, None, {"findings": findings})


def parse_check_report(path: Path) -> GateResult:
    report = json.loads(Path(path).read_text(encoding="utf-8"))
    outcomes: dict[str, str] = {}
    errors = []
    for result in report.get("results", []):
        if result.get("error"):
            errors.append(result["error"])
        for name, check in (result.get("checks") or {}).items():
            outcomes[name] = check.get("outcome", "")
    failed = sorted(k for k, v in outcomes.items() if v == "fail")
    passed = sorted(k for k, v in outcomes.items() if v == "pass")
    judged = len(failed) + len(passed)
    return GateResult(
        "harbor_check", bool(outcomes) and not failed and not errors,
        round(len(passed) / judged, 3) if judged else None,
        {"outcomes": outcomes, "failed": failed, "errors": errors, "report": str(path)},
    )


def check_gate(task_dir: Path, jobs_dir: Path, model: str = "anthropic/claude-opus-5-5",
               env: dict[str, str] | None = None, agent_kwargs: dict[str, str] | None = None,
               timeout: int = 3600) -> GateResult:
    harbor = shutil.which("harbor") or "harbor"
    jobs_dir = Path(jobs_dir)
    jobs_dir.mkdir(parents=True, exist_ok=True)
    cmd = [harbor, "check", str(task_dir), "-a", "terminus-2", "-m", model, "-o", str(jobs_dir)]
    for key, value in (agent_kwargs or {}).items():
        cmd += ["--ak", f"{key}={value}"]
    before = set(jobs_dir.rglob("check_report.json"))
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env={**os.environ, **(env or {})})
    reports = sorted(set(jobs_dir.rglob("check_report.json")) - before, key=lambda p: p.stat().st_mtime)
    if not reports:
        return GateResult("harbor_check", False, None,
                          {"error": f"no report (exit {proc.returncode})", "stderr": proc.stderr[-3000:]})
    result = parse_check_report(reports[-1])
    result.details["trial_dirs"] = [str(path) for path, _ in parse_trial_results(reports[-1].parent)]
    return result
