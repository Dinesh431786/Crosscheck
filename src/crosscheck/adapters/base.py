"""Test-runner adapter interface: the only language-specific part of grading."""

from __future__ import annotations

from typing import Protocol


class Adapter(Protocol):
    name: str

    def test_command(self, test_dir: str, config: str | None = None) -> str:
        """Shell command (run from /app) that executes the whole suite and writes outcomes.jsonl.
        `config` is the repository's test-runner config file, read from a pristine copy in the verifier."""
        ...

    def select_command(self, paths: list[str], test_dir: str = "tests", config: str | None = None) -> str:
        """Shell command (run from /app) that executes only the given repo-relative test files."""
        ...

    def support_files(self) -> dict[str, str]:
        """Files (name -> content) copied into the task's tests/ directory and the verifier image."""
        ...

    def outcomes_path(self) -> str:
        """Where the test run writes its JSON-lines outcomes inside the verifier container."""
        ...

    def verifier_setup(self) -> list[str]:
        """Extra Dockerfile lines for the verifier image (runner-specific hardening)."""
        ...
