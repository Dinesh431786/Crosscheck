"""S5 — consensus: blind tests must fail on the base commit and pass on the blind implementation,
with every regression test still passing. Disagreements go to an arbiter whose rulings are logged."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Literal

from crosscheck.models import SpecDoc
from crosscheck.prompts import load_prompt
from crosscheck.stages.authoring import RoleOutput

ARBITER_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["spec_ambiguous", "test_wrong", "impl_wrong"]},
        "explanation": {"type": "string"},
    },
    "required": ["verdict", "explanation"],
    "additionalProperties": False,
}


@dataclass
class Ctx:
    sandbox: object  # Sandbox-like: run_tests(...), last_logs
    llm: object  # LLMClient-like: complete(...)
    p2p: list[str]
    run_role: Callable[..., RoleOutput]  # (role, spec, feedback="") -> RoleOutput
    revise: Callable[[SpecDoc, str], SpecDoc]
    test_dir: str = "tests"
    repo: str = "pallets/click"
    tag: str = "8.5.1"
    model: str = "claude-opus-5-5"
    # which feature-test ids may be fail-to-pass (the adapter's rule; e.g. vitest type-check entries are not)
    f2p_filter: Callable[[list[str]], list[str]] = list


@dataclass
class ConsensusResult:
    status: Literal["agreed", "dropped"]
    rounds: int
    rulings: list[dict] = field(default_factory=list)
    spec: SpecDoc | None = None
    solution_patch: str = ""
    test_files: dict[str, str] = field(default_factory=dict)
    f2p: list[str] = field(default_factory=list)
    removed_base_passing: list[str] = field(default_factory=list)
    reason: str = ""


def _feature_ids(outcomes: dict[str, str], test_files: dict[str, str]) -> list[str]:
    prefixes = tuple(f"{path}::" for path in test_files)
    return sorted(k for k in outcomes if k.startswith(prefixes))


def _log_excerpt(sandbox, limit: int = 12000) -> str:
    logs = getattr(sandbox, "last_logs", None) or []
    if not logs:
        return "(no log available)"
    path = Path(logs[-1])
    text = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    return text[-limit:]


def _arbitrate(spec: SpecDoc, impl: RoleOutput, tests: RoleOutput, failing: list[str], ctx: Ctx) -> dict:
    tests_text = "\n\n".join(f"# {path}\n{src}" for path, src in tests.test_files.items())
    user = (
        f"Specification:\n{spec.render()}\n\nImplementation diff:\n{impl.patch}\n\n"
        f"Acceptance tests:\n{tests_text}\n\nFailing tests:\n" + "\n".join(failing) +
        f"\n\nTest output (tail):\n{_log_excerpt(ctx.sandbox)}"
    )
    response = ctx.llm.complete(
        role="arbiter", provider="anthropic", model=ctx.model,
        system=load_prompt("arbiter").format(repo=ctx.repo, tag=ctx.tag),
        user=user, schema=ARBITER_SCHEMA, effort="high",
    )
    return dict(response.data)


def run_consensus(spec: SpecDoc, impl: RoleOutput, tests: RoleOutput, ctx: Ctx, max_rounds: int = 3) -> ConsensusResult:
    rulings: list[dict] = []
    retried_empty_tests = False
    rounds = 1
    while True:
        base = ctx.sandbox.run_tests(patch=None, test_files=tests.test_files)[0]
        ref = ctx.sandbox.run_tests(patch=impl.patch or None, test_files=tests.test_files)[0]
        feature = ctx.f2p_filter(_feature_ids(ref, tests.test_files))
        removed = [k for k in feature if base.get(k) == "passed"]
        f2p = [k for k in feature if k not in removed]

        if not f2p:
            if retried_empty_tests:
                return ConsensusResult("dropped", rounds, rulings, spec, impl.patch, tests.test_files, [], removed,
                                       reason="no feature test fails on the base commit")
            retried_empty_tests = True
            tests = ctx.run_role("test_author", spec, "No test in your file fails on the unmodified repository; "
                                 "every test must exercise the new feature and fail until it is implemented.")
            rounds += 1
            continue

        failing = [k for k in f2p if ref.get(k) != "passed"]
        regressions = [k for k in ctx.p2p if ref.get(k) != "passed"]
        if not failing and not regressions:
            kept = {path: src for path, src in tests.test_files.items()}
            return ConsensusResult("agreed", rounds, rulings, spec, impl.patch, kept, f2p, removed)
        if rounds >= max_rounds:
            return ConsensusResult("dropped", rounds, rulings, spec, impl.patch, tests.test_files, f2p, removed,
                                   reason=f"no agreement after {rounds} rounds")

        if regressions:
            ruling = {"verdict": "impl_wrong",
                      "explanation": "The implementation breaks existing tests: " + ", ".join(regressions[:20])}
        else:
            ruling = _arbitrate(spec, impl, tests, failing, ctx)
        ruling["round"] = rounds
        rulings.append(ruling)

        if ruling["verdict"] == "spec_ambiguous":
            spec = ctx.revise(spec, ruling["explanation"])
            impl = ctx.run_role("implementer", spec)
            tests = ctx.run_role("test_author", spec)
        elif ruling["verdict"] == "test_wrong":
            tests = ctx.run_role("test_author", spec, ruling["explanation"])
        else:
            impl = ctx.run_role("implementer", spec, ruling["explanation"])
        rounds += 1
