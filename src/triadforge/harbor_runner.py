"""Run tasks through the Harbor CLI with the organisers' exact command and parse rewards."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class HarborRun:
    agent: str
    rewards: list[float | None]
    job_dir: Path
    trial_dirs: list[Path] = field(default_factory=list)
    returncode: int = 0
    command: list[str] = field(default_factory=list)


def parse_trial_results(root: Path) -> list[tuple[Path, float | None]]:
    """Find trial-level result.json files under `root` and extract each reward."""
    found = []
    for path in sorted(Path(root).rglob("result.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict) or "trial_name" not in data:
            continue
        verifier = data.get("verifier_result") or {}
        rewards = verifier.get("rewards") or {}
        reward = rewards.get("reward")
        found.append((path.parent, None if reward is None else float(reward)))
    return found


def parse_agent_usage(trial_dir: Path) -> dict[str, int]:
    """Token usage the agent reported for one trial (LiteLLM counts; n_input_tokens includes cached)."""
    usage = {"input_tokens": 0, "output_tokens": 0, "cache_tokens": 0}
    path = Path(trial_dir) / "result.json"
    if not path.exists():
        return usage
    agent = (json.loads(path.read_text(encoding="utf-8")).get("agent_result") or {})
    usage["input_tokens"] = int(agent.get("n_input_tokens") or 0)
    usage["output_tokens"] = int(agent.get("n_output_tokens") or 0)
    usage["cache_tokens"] = int(agent.get("n_cache_tokens") or 0)
    return usage


def run_harbor(
    task_dir: Path,
    agent: str,
    out_dir: Path,
    k: int = 1,
    model: str | None = None,
    env: dict[str, str] | None = None,
    timeout: int = 7200,
    agent_kwargs: dict[str, str] | None = None,
) -> HarborRun:
    """`harbor run -p <task_dir> -a <agent> -k <k> -o <jobs> --no-delete -y` (+ `-m <model>`, `--ak k=v`)."""
    harbor = shutil.which("harbor") or "harbor"
    jobs = Path(out_dir) / f"{Path(task_dir).name}-{agent.replace('/', '_')}-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}"
    jobs.mkdir(parents=True, exist_ok=True)
    cmd = [harbor, "run", "-p", str(task_dir), "-a", agent, "-k", str(k), "-o", str(jobs), "--no-delete", "-y"]
    if model:
        cmd += ["-m", model]
    for key, value in (agent_kwargs or {}).items():
        cmd += ["--ak", f"{key}={value}"]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env={**os.environ, **(env or {})})
    (jobs / "harbor-cli.log").write_text(f"$ {' '.join(cmd)}\n\n{proc.stdout}\n{proc.stderr}", encoding="utf-8")
    trials = parse_trial_results(jobs)
    return HarborRun(
        agent=agent,
        rewards=[reward for _, reward in trials],
        job_dir=jobs,
        trial_dirs=[path for path, _ in trials],
        returncode=proc.returncode,
        command=cmd,
    )
