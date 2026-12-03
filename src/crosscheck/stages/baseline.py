"""S0 — baseline: the repository's own suite must pass 100% at the base commit, every run."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class BaselineReport:
    all_passed: bool
    p2p: list[str] = field(default_factory=list)
    flaky: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    runs: int = 0
    excluded: list[str] = field(default_factory=list)  # unstable tests left out of pass-to-pass (when allowed)

    def save(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "BaselineReport":
        return cls(**json.loads(Path(path).read_text(encoding="utf-8")))


def classify_runs(runs: list[dict[str, str]], exclude_unstable: bool = False) -> BaselineReport:
    """Stable passes -> P2P pool; mixed results -> flaky; never passing (and not always skipped) -> failures.
    With `exclude_unstable`, mixed results are listed as excluded instead and do not fail the baseline."""
    ids = sorted(set().union(*runs)) if runs else []
    p2p, flaky, failures = [], [], []
    for test_id in ids:
        results = [run.get(test_id) for run in runs]
        if all(r == "passed" for r in results):
            p2p.append(test_id)
        elif all(r == "skipped" for r in results):
            continue
        elif any(r == "passed" for r in results):
            flaky.append(test_id)
        else:
            failures.append(test_id)
    excluded = flaky if exclude_unstable else []
    flaky = [] if exclude_unstable else flaky
    return BaselineReport(all_passed=not flaky and not failures, p2p=p2p, flaky=flaky, failures=failures,
                          runs=len(runs), excluded=excluded)


def run_baseline(sandbox, runs: int = 3, exclude_unstable: bool = False) -> BaselineReport:
    return classify_runs(sandbox.run_tests(patch=None, test_files={}, runs=runs), exclude_unstable)
