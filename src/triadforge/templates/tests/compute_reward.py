"""Compute the Harbor reward for a TriadForge task (standard library only).

Rule (organisers' spec): if any pass-to-pass (regression) test does not pass, the
reward is 0.0; otherwise it is the share of fail-to-pass (feature) tests that pass.
A feature test that failed, errored, was skipped, or never ran counts as failing.

Usage: python compute_reward.py OUTCOMES_JSONL F2P_JSON P2P_JSON OUT_DIR
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def load_outcomes(path: Path) -> dict[str, str]:
    outcomes: dict[str, str] = {}
    p = Path(path)
    if not p.exists():
        return outcomes
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            record = json.loads(line)
            outcomes[record["nodeid"]] = record["outcome"]
    return outcomes


def compute_reward(outcomes: dict[str, str], f2p: list[str], p2p: list[str]) -> dict:
    if not f2p:
        raise ValueError("a task needs at least one fail-to-pass test")
    p2p_failed = [t for t in p2p if outcomes.get(t) != "passed"]
    f2p_passed = sum(1 for t in f2p if outcomes.get(t) == "passed")
    reward = 0.0 if p2p_failed else f2p_passed / len(f2p)
    return {
        "reward": float(reward),
        "f2p_passed": f2p_passed,
        "f2p_total": len(f2p),
        "f2p_failed": [t for t in f2p if outcomes.get(t) != "passed"],
        "p2p_total": len(p2p),
        "p2p_failed": p2p_failed,
    }


def main(argv: list[str]) -> int:
    outcomes_path, f2p_path, p2p_path, out_dir = (Path(a) for a in argv[:4])
    result = compute_reward(
        load_outcomes(outcomes_path),
        json.loads(f2p_path.read_text(encoding="utf-8")),
        json.loads(p2p_path.read_text(encoding="utf-8")),
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "reward.txt").write_text(f"{result['reward']}\n", encoding="utf-8")
    (out_dir / "reward_details.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"reward={result['reward']} f2p={result['f2p_passed']}/{result['f2p_total']} p2p_failed={len(result['p2p_failed'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
