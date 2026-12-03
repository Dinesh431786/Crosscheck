"""Core data types shared by every stage."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Category = Literal[
    "param_type",
    "param_attribute",
    "parsing_rule",
    "help_output",
    "env_config",
    "error_reporting",
    "introspection",
    "interaction",
]
CATEGORIES: tuple[str, ...] = Category.__args__  # type: ignore[attr-defined]


@dataclass(frozen=True)
class RepoProfile:
    name: str
    url: str
    tag: str
    commit: str
    license: str
    language: str
    base_image: str
    install_cmds: list[str]
    test_dir: str
    src_roots: list[str]
    env: dict[str, str]
    adapter: str = "pytest"
    test_deps: list[str] = field(default_factory=list)  # pinned, baked into the verifier image only
    system_packages: list[str] = field(default_factory=list)  # apt packages the repo's own test suite needs
    test_config: str | None = None  # repo-relative test-runner config; the verifier uses a pristine copy
    graded_paths: list[str] = field(default_factory=list)  # repo dirs whose non-test files are graded (synced)
    src_exclude: list[str] = field(default_factory=list)  # globs under src_roots that are not product source
    artifact_exclude: list[str] = field(default_factory=list)  # Harbor artifact excludes (e.g. node_modules)
    task_cpus: int = 2  # task container limits; the sandbox runs gates under the same limits
    task_memory_mb: int = 4096
    baseline_runs: int = 3
    exclude_unstable: bool = False  # True: tests with mixed baseline results are excluded, not fatal
    install_user: str | None = None  # user that runs the install commands in the environment image
    setup_cmds: list[str] = field(default_factory=list)  # run as root before install_cmds (with install_user)
    api_hint: str = ""  # appended after "existing public APIs of the library" in the test author's prompt
    # run in the pristine checkout after the agent's source is synced, before a full grading run (e.g. a
    # rebuild when some tests read build output); selected feature-test runs skip them
    grade_setup_cmds: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)  # feature-card categories; empty = click's CATEGORIES


@dataclass(frozen=True)
class Seed:
    seed_id: str
    source: Literal["issue", "llm"]
    title: str
    body: str
    url: str | None = None
    issue_number: int | None = None


@dataclass(frozen=True)
class FeatureCard:
    card_id: str
    seed_id: str
    title: str
    summary: str
    category: Category
    modules: frozenset[str]
    interacts_with: frozenset[str]
    size: Literal["S", "M", "L"]


@dataclass(frozen=True)
class Requirement:
    rid: str
    text: str


@dataclass
class SpecDoc:
    slug: str
    title: str
    context: str
    requirements: list[Requirement]
    interface: str
    examples: str
    out_of_scope: str
    grading: str = ""  # set by the factory when the profile grades only some paths (stated to every reader)

    def render(self) -> str:
        """Render the agent-facing instruction.md."""
        reqs = "\n".join(f"{r.rid}. {r.text}" for r in self.requirements)
        return (
            f"# {self.title}\n\n"
            f"## Context\n\n{self.context.strip()}\n\n"
            f"## Requirements\n\n{reqs}\n\n"
            f"## Interface\n\n{_fenced(self.interface)}\n\n"
            f"## Examples (normative)\n\n{_fenced(self.examples)}\n\n"
            f"## Out of scope\n\n{self.out_of_scope.strip()}\n"
            + (f"\n## Graded files\n\n{self.grading.strip()}\n" if self.grading else "")
        )


def _fenced(section: str) -> str:
    """Interface and examples are code: fence them unless the author already used fences (unfenced code
    renders as prose, and a '# comment' line would read as a Markdown heading)."""
    text = section.strip()
    return text if "```" in text else f"```\n{text}\n```"


@dataclass
class TaskBundle:
    slug: str
    card: FeatureCard
    spec: SpecDoc
    solution_patch: str
    test_files: dict[str, str]
    f2p: list[str]
    p2p: list[str]
    metadata: dict = field(default_factory=dict)


@dataclass
class GateResult:
    gate: str
    passed: bool
    score: float | None = None
    details: dict = field(default_factory=dict)
