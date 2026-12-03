"""Solver experiment: run more agents on the shipped tasks to measure how hard they are, without changing
them. Each failure is judged (solver_wrong vs test_overspecified) like the solver panel's."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from crosscheck.adapters import get_adapter
from crosscheck.gates.solvers import solver_gate
from crosscheck.harbor_runner import HarborRun, run_harbor
from crosscheck.models import TaskBundle
from crosscheck.validate import bundle_from_task_dir


def solver_experiment(
    task_dirs: list[Path], models: list[str], out_dir: Path, *,
    run_fn: Callable[..., HarborRun] = run_harbor,
    judge_factory: Callable[[TaskBundle], Callable] | None = None,
    settings_fn: Callable[[str], tuple[dict, dict]] | None = None,
    on_trials: Callable[[str, list[str]], None] | None = None,
    profile=None,
) -> dict:
    """Run every model once on every task; write and return per-task rewards and rulings, and per model the
    solve rate (reward 1.0) and the mean reward over the trials that produced one."""
    out_dir = Path(out_dir)
    tasks: dict[str, dict] = {}
    for task_dir in map(Path, task_dirs):
        bundle = (bundle_from_task_dir(task_dir, profile.test_dir, get_adapter(profile.adapter)) if profile
                  else bundle_from_task_dir(task_dir))
        gate = solver_gate(task_dir, models, out_dir / "jobs" / task_dir.name, bundle=bundle, run_fn=run_fn,
                           judge_fn=judge_factory(bundle) if judge_factory else None, settings_fn=settings_fn)
        for model, trials in gate.details["trial_dirs"].items():
            if on_trials:
                on_trials(model, trials)
        tasks[task_dir.name] = {key: gate.details[key] for key in ("rewards", "difficulty", "rulings", "trial_dirs")}

    def rewards_of(model):
        return [t["rewards"][model] for t in tasks.values() if t["rewards"][model] is not None]

    def rate(model):  # over the trials that produced a reward; a model with none has no rate (not 0%)
        rewards = rewards_of(model)
        return sum(r == 1.0 for r in rewards) / len(rewards) if rewards else None

    result = {
        "models": models,
        "tasks": tasks,
        "solve_rate": {m: rate(m) for m in models},
        "mean_reward": {m: (sum(rewards_of(m)) / len(rewards_of(m)) if rewards_of(m) else None) for m in models},
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "solver-experiment.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
