"""Re-check, after a run, that no candidate the novelty screen let through proposes a name that already exists on
the repository's upstream main (the check the novelty stage makes during a run).

Written after a bug was found: the upstream-main worktree was created inside the base checkout when the work
directory was relative, so during the click runs this check read an empty directory and could never fire.

Usage: python scripts/check_main_novelty.py PROFILE RUN_ID [RUN_ID ...]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from crosscheck.pipeline import latest_stage
from crosscheck.profile import load_profile
from crosscheck.repo import _git, ensure_main_checkout
from crosscheck.stages.surface import build_surface_map


def main(argv: list[str]) -> int:
    profile = load_profile(Path(argv[0]))
    checkout = ensure_main_checkout(profile, Path(".work/posthoc-repos"))
    surface = build_surface_map(checkout, profile.src_roots)
    print(f"upstream main {_git('rev-parse', 'HEAD', cwd=checkout)[:12]} "
          f"({_git('log', '-1', '--format=%cs', cwd=checkout)}): {len(surface.entries)} API entries")
    found = 0
    for run_id in argv[1:]:
        state = json.loads(Path(f"runs/{run_id}/state.json").read_text(encoding="utf-8"))
        shipped = set(json.loads(Path(f"runs/{run_id}/summary.json").read_text(encoding="utf-8"))["shipped"])
        names, hits = 0, []
        for candidate, stages in state.items():
            verdict = stages.get("novelty") if candidate != "_run" else None
            if not verdict or not verdict.get("novel"):
                continue
            record = latest_stage(stages, "validated")
            slug = record["slug"] if record else None
            for name in verdict.get("proposed_names", []):
                names += 1
                if surface.has_symbol(name):
                    hits.append(f"{candidate} ({slug or 'not validated'}{', shipped' if slug in shipped else ''}): {name}")
        found += len(hits)
        print(f"run {run_id}: {names} names proposed by candidates that passed the novelty screen; "
              f"already on upstream main: {len(hits)}")
        for hit in hits:
            print(f"  {hit}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
