"""Host-side checkouts: the base commit and upstream main (for the "already exists on main" novelty check)."""

import subprocess
from dataclasses import replace


def _git(*args, cwd):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True,
                   capture_output=True)


def _upstream(tmp_path):
    """A local 'upstream' repository: the base commit, then one more commit on main that adds a symbol."""
    up = tmp_path / "upstream"
    up.mkdir()
    _git("init", "-q", "-b", "main", cwd=up)
    (up / "lib.py").write_text("def old():\n    pass\n", encoding="utf-8")
    _git("add", ".", cwd=up)
    _git("commit", "-q", "-m", "base", cwd=up)
    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=up, capture_output=True, text=True).stdout.strip()
    (up / "lib.py").write_text("def old():\n    pass\n\n\ndef added_on_main():\n    pass\n", encoding="utf-8")
    _git("commit", "-q", "-am", "main moves on", cwd=up)
    return up, base


def test_main_checkout_exists_where_returned_with_a_relative_workdir(tmp_path, monkeypatch, click_profile):
    """Runs use a relative workdir (.work-clean); the upstream-main worktree must be created at the returned path,
    not nested inside the base checkout (git resolves a relative worktree path against its cwd)."""
    from crosscheck.repo import ensure_main_checkout

    up, base = _upstream(tmp_path)
    profile = replace(click_profile, name="lib", url=str(up), commit=base)
    monkeypatch.chdir(tmp_path)
    main = ensure_main_checkout(profile, tmp_path.relative_to(tmp_path) / ".work" / "repos")
    assert (tmp_path / main / "lib.py").exists()
    assert "added_on_main" in (tmp_path / main / "lib.py").read_text(encoding="utf-8")
    again = ensure_main_checkout(profile, tmp_path.relative_to(tmp_path) / ".work" / "repos")  # a resumed run
    assert (tmp_path / again / "lib.py").exists()
