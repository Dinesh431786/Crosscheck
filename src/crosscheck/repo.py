"""Host-side checkouts of the target repository (base commit, and upstream main for novelty checks)."""

from __future__ import annotations

import subprocess
from pathlib import Path

from crosscheck.models import RepoProfile


def _git(*args: str, cwd: Path | None = None) -> str:
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout.strip()


def ensure_checkout(profile: RepoProfile, root: Path) -> Path:
    """Checkout of profile.url at profile.commit under root (idempotent)."""
    dest = Path(root) / f"{profile.name}-{profile.commit[:12]}"
    if (dest / ".git").exists():
        if _git("rev-parse", "HEAD", cwd=dest) == profile.commit:
            return dest
        _git("checkout", "-q", profile.commit, cwd=dest)
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    _git("clone", "-q", "--no-checkout", profile.url, str(dest))
    _git("checkout", "-q", profile.commit, cwd=dest)
    return dest


def ensure_main_checkout(profile: RepoProfile, root: Path, branch: str = "main") -> Path:
    """Latest upstream `branch`, used to prove a feature does not exist upstream after the tag."""
    base = ensure_checkout(profile, root)
    # absolute: git runs inside the base checkout and would resolve a relative path against it (the worktree
    # then lands nested inside the base checkout and the returned path does not exist)
    dest = (Path(root) / f"{profile.name}-{branch}").resolve()
    _git("fetch", "-q", "origin", branch, cwd=base)
    head = _git("rev-parse", "FETCH_HEAD", cwd=base)
    if dest.exists():
        _git("checkout", "-q", "--detach", head, cwd=dest)
    else:
        _git("worktree", "prune", cwd=base)
        _git("worktree", "add", "-q", "--detach", str(dest), head, cwd=base)
    if not (dest / ".git").exists():
        raise RuntimeError(f"upstream {branch} checkout missing at {dest}")
    return dest
