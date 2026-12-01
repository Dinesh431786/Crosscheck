"""Test-runner adapter interface: the only language-specific part of grading."""

from __future__ import annotations

from typing import Protocol


class Adapter(Protocol):
    name: str

    def test_command(self, test_dir: str) -> str:
        """Shell command (run from /app) that executes the whole suite and writes outcomes.jsonl."""
        ...

    def select_command(self, paths: list[str]) -> str:
        """Shell command (run from /app) that executes only the given repo-relative test files."""
        ...

    def support_files(self) -> dict[str, str]:
        """Files (name -> content) copied into the task's tests/ directory and the verifier image."""
        ...

    def outcomes_path(self) -> str:
        """Where the test run writes its JSON-lines outcomes inside the verifier container."""
        ...
