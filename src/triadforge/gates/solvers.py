"""Solver panel: real agents attempt the finished task from instruction.md only (via Harbor).
Rewards label difficulty; every failure is judged for unfair (over-specified) tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from triadforge.harbor_runner import HarborRun, run_harbor
from triadforge.models import GateResult, TaskBundle
from triadforge.prompts import load_prompt

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["solver_wrong", "test_overspecified"]},
        "explanation": {"type": "string"},
    },
    "required": ["verdict", "explanation"],
    "additionalProperties": False,
}


def difficulty(rewards: list[float | None]) -> str:
    known = [r for r in rewards if r is not None]
    if not known:
        return "unknown"
    if all(r == 1.0 for r in known):
        return "easy"
    if any(r == 1.0 for r in known):
        return "medium"
    return "hard"


def _failure_evidence(run: HarborRun) -> str:
    if not run.trial_dirs:
        return "(no trial directory)"
    verifier = Path(run.trial_dirs[0]) / "verifier"
    parts = []
    details = verifier / "reward_details.json"
    if details.exists():
        data = json.loads(details.read_text(encoding="utf-8"))
        parts.append("Failing feature tests: " + ", ".join(data.get("f2p_failed", [])))
        if data.get("p2p_failed"):
            parts.append("Broken regression tests: " + ", ".join(data["p2p_failed"][:20]))
    log = verifier / "pytest.log"
    if log.exists():
        parts.append(log.read_text(encoding="utf-8", errors="replace")[-10000:])
    return "\n\n".join(parts) or "(no verifier output)"


def make_llm_judge(llm, bundle: TaskBundle, model: str = "claude-opus-5-5") -> Callable[[str, HarborRun], dict]:
    tests = "\n\n".join(f"# {p}\n{s}" for p, s in bundle.test_files.items())

    def judge(solver_model: str, run: HarborRun) -> dict:
        response = llm.complete(
            role="solver_judge", provider="anthropic", model=model, system=load_prompt("solver_judge"),
            user=f"Instruction:\n{bundle.spec.render()}\n\nHidden tests:\n{tests}\n\n"
                 f"Verifier output for agent {solver_model}:\n{_failure_evidence(run)}",
            schema=JUDGE_SCHEMA, effort="high",
        )
        return dict(response.data)

    return judge


def solver_gate(
    task_dir: Path, models: list[str], work: Path, *, bundle: TaskBundle,
    run_fn: Callable[..., HarborRun] = run_harbor,
    judge_fn: Callable[[str, HarborRun], dict] | None = None,
    settings_fn: Callable[[str], tuple[dict, dict]] | None = None,
    max_turns: int = 80,
) -> GateResult:
    rewards: dict[str, float | None] = {}
    trial_dirs: dict[str, list[str]] = {}
    rulings: list[dict] = []
    for model in models:
        env, kwargs = settings_fn(model) if settings_fn else ({}, {})
        run = run_fn(task_dir, "terminus-2", Path(work), model=model, env=env,
                     agent_kwargs={"max_turns": str(max_turns), **kwargs})
        reward = run.rewards[0] if run.rewards else None
        rewards[model] = reward
        trial_dirs[model] = [str(d) for d in run.trial_dirs]
        if reward is not None and reward < 1.0 and judge_fn is not None:
            rulings.append({"model": model, **judge_fn(model, run)})
    unfair = [r for r in rulings if r["verdict"] == "test_overspecified"]
    return GateResult("solver_panel", not unfair, None,
                      {"rewards": rewards, "difficulty": difficulty(list(rewards.values())), "rulings": rulings,
                       "trial_dirs": trial_dirs})
