"""Test-runner adapter interface: the only language-specific part of grading."""

from __future__ import annotations

from typing import Protocol


class Adapter(Protocol):
    name: str
    language: str  # source language of the repository ("python", "typescript")
    runner: str  # test runner named in prompts ("pytest", "vitest")
    source_suffixes: tuple[str, ...]  # product source files the mutation and API-surface stages read
    verifier_template: str  # template (under templates/) rendered as the verifier's runner.sh
    pristine_readonly: tuple[str, ...]  # pristine paths in the verifier image made read-only

    def feature_test_path(self, test_dir: str, slug: str) -> str:
        """Repo-relative path of the hidden feature-test file for a task."""
        ...

    def is_feature_test(self, path: str, test_dir: str) -> bool:
        """True for a hidden feature-test file written by the factory (not a repository test)."""
        ...

    def select_script(self, profile, paths: list[str]) -> str:
        """Body of the sandbox run script that executes only the given repo-relative test files."""
        ...

    def f2p_filter(self, ids: list[str]) -> list[str]:
        """Fail-to-pass ids that may be graded (e.g. drops ids a runner cannot report reliably)."""
        ...

    def agent_test_command(self, target: str) -> str:
        """The command an authoring agent runs (from the repository root) to test a file or directory."""
        ...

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
