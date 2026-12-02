"""`python -m crosscheck` (same as the `crosscheck` command; useful where script launchers are blocked)."""

from crosscheck.cli import app

app(prog_name="crosscheck")
