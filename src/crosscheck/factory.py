"""LiveFactory: the real implementation of every pipeline stage for one repository profile."""

from __future__ import annotations

import json
import shutil
from dataclasses import replace
from pathlib import Path

import yaml

from crosscheck.diversity import measure
from crosscheck.gates.harbor_checks import lint_gate
from crosscheck.gates.leakage import leakage_gate
from crosscheck.gates.mutation import equivalence_filter, mutation_gate, rescore_with_equivalents
from crosscheck.gates.overfit import overfit_gate
from crosscheck.gates.semantic import semantic_gate
from crosscheck.gates.solvers import make_llm_judge, solver_gate
from crosscheck.harbor_runner import parse_agent_usage, run_harbor
from crosscheck.models import CATEGORIES, GateResult, RepoProfile, TaskBundle
from crosscheck.package import write_task
from crosscheck.repo import ensure_checkout, ensure_main_checkout
from crosscheck.sandbox import Sandbox
from crosscheck.stages.authoring import RoleOutput, model_settings, run_role
from crosscheck.stages.baseline import run_baseline
from crosscheck.stages.consensus import Ctx, run_consensus
from crosscheck.stages.novelty import check_novelty
from crosscheck.stages.planner import make_card
from crosscheck.stages.seeds import load_seeds, propose_seeds
from crosscheck.stages.spec import revise_spec, source_text, write_spec
from crosscheck.stages.surface import build_surface_map


def ledger_identity(agent_model: str) -> tuple[str, str]:
    """Map a LiteLLM model string used by Harbor agents to (ledger provider, priced model)."""
    prefix, _, name = agent_model.partition("/")
    return ("anthropic", name) if prefix == "anthropic" else ("azure", name)


def track_agent_spend(llm, role: str, model: str, trial_dirs) -> None:
    """Record what Harbor agent trials spent (as reported in each trial's result.json) in the cost ledger."""
    provider, priced = ledger_identity(model)
    for trial in trial_dirs:
        usage = parse_agent_usage(Path(trial))
        llm.record_external(role=role, provider=provider, model=priced, input_tokens=usage["input_tokens"],
                            output_tokens=usage["output_tokens"], cache_tokens=usage["cache_tokens"])


class LiveFactory:
    def __init__(self, profile: RepoProfile, workdir: Path, run_dir: Path, llm, *, models: dict,
                 seeds_path: Path, ship_dir: Path, repo_slug: str, llm_seeds: int = 6):
        self.profile, self.llm, self.models = profile, llm, models
        self.workdir, self.run_dir, self.ship_dir = Path(workdir), Path(run_dir), Path(ship_dir)
        self.seeds_path, self.repo_slug, self.llm_seeds = Path(seeds_path), repo_slug, llm_seeds
        self.sandbox = Sandbox(profile, self.workdir / "sandbox")
        self.base = ensure_checkout(profile, self.workdir / "repos")
        self._main = None
        self._surface = self._main_surface = self._src = None
        self.p2p: list[str] = []

    # ---- lazily built context -----------------------------------------------------------------
    @property
    def surface(self):
        if self._surface is None:
            self._surface = build_surface_map(self.base, self.profile.src_roots, *self._source_filter())
        return self._surface

    @property
    def main_surface(self):
        if self._main_surface is None:
            self._main = ensure_main_checkout(self.profile, self.workdir / "repos")
            self._main_surface = build_surface_map(self._main, self.profile.src_roots, *self._source_filter())
        return self._main_surface

    @property
    def src_text(self) -> str:
        if self._src is None:
            self._src = source_text(self.base, self.profile.src_roots, *self._source_filter())
        return self._src

    def _source_filter(self) -> tuple[tuple[str, ...], list[str]]:
        """Which files count as product source: the adapter's suffixes minus the profile's excludes."""
        return self.sandbox.adapter.source_suffixes, self.profile.src_exclude

    def _common(self) -> dict:
        return {"repo": self.repo_slug, "tag": self.profile.tag}

    def _track(self, role: str, model: str, trial_dirs) -> None:
        track_agent_spend(self.llm, role, model, trial_dirs)

    # ---- stages -----------------------------------------------------------------------------
    def set_p2p(self, p2p: list[str]) -> None:
        self.p2p = list(p2p)

    def baseline_p2p(self) -> list[str]:
        report = run_baseline(self.sandbox, runs=self.profile.baseline_runs,
                              exclude_unstable=self.profile.exclude_unstable)
        report.save(self.run_dir / "baseline.json")
        if not report.all_passed:
            raise RuntimeError(f"baseline not green: {len(report.failures)} failing, {len(report.flaky)} flaky")
        self.p2p = report.p2p
        return report.p2p

    def seeds(self):
        issues = load_seeds(self.seeds_path)
        proposed = (propose_seeds(self.llm, self.surface, self.llm_seeds, categories=self.profile.categories,
                                  **self._common()) if self.llm_seeds else [])
        return issues + proposed

    def novelty(self, seed):
        return check_novelty(seed, self.surface, self.main_surface, self.llm, **self._common())

    def card(self, seed):
        return make_card(seed, self.surface, self.llm, categories=self.profile.categories or CATEGORIES,
                         **self._common())

    def spec(self, card, seed):
        return self._graded(write_spec(card, seed, self.surface, self.src_text, self.llm, **self._common()))

    def revise(self, spec, ruling):
        return self._graded(revise_spec(spec, ruling, self.llm, src_text=self.src_text, **self._common()))

    def _graded(self, spec):
        """State the graded paths in the instruction when the profile grades only some paths (the verifier
        ignores changes anywhere else, so every reader -- authors, solvers, agents -- must know)."""
        if not self.profile.graded_paths:
            return spec
        paths = ", ".join(f"`{p}`" for p in self.profile.graded_paths)
        return replace(spec, grading=(
            f"Only your changes to non-test files under {paths} are graded. Changes anywhere else (configuration, "
            "dependencies, build files, existing tests) are not graded, so the feature must not rely on them and "
            "must not add dependencies."))

    def author(self, role, spec, feedback: str = ""):
        self.llm.check_budget("anthropic")
        self.llm.check_budget("azure")
        model = self.models[role]
        out = run_role(role, spec, self.profile, model, self.workdir / "authoring" / spec.slug, feedback=feedback)
        if out.trial_dir:
            self._track(f"agent:{role}", model, [out.trial_dir])
        return out

    def consensus(self, spec, impl, tests):
        ctx = Ctx(sandbox=self.sandbox, llm=self.llm, p2p=self.p2p, test_dir=self.profile.test_dir,
                  f2p_filter=self.sandbox.adapter.f2p_filter,
                  run_role=lambda role, s, feedback="": self.author(role, s, feedback),
                  revise=self.revise,
                  **self._common())
        return run_consensus(spec, impl, tests, ctx)

    def gates(self, bundle: TaskBundle) -> list[GateResult]:
        mutation = mutation_gate(bundle, self.sandbox, self.base)
        if not mutation.passed and mutation.details.get("survivors"):
            mutation = rescore_with_equivalents(mutation, equivalence_filter(mutation, bundle, self.llm))
        azure = self.models["direct_azure"]
        return [
            mutation,
            semantic_gate(bundle, self.sandbox, self.llm, self.base, model=azure),
            overfit_gate(bundle, self.sandbox, self.llm, self.base, model=azure),
            leakage_gate(bundle),
        ]

    def repair_tests(self, bundle: TaskBundle, failures: list[GateResult]) -> TaskBundle | None:
        notes = []
        for gate in failures:
            if gate.gate == "mutation":
                notes.append("These deliberately broken implementations still passed your tests: " +
                             "; ".join(f"{s['file']}:{s['line']} {s['description']}" for s in gate.details["survivors"][:15]))
            elif gate.gate == "semantic_mutants":
                notes.append("These plausible-but-wrong implementations still passed your tests: " +
                             "; ".join(s["description"] for s in gate.details["survivors"]))
            elif gate.gate == "overfit_probe":
                d = gate.details
                notes.append(
                    f"An implementation that only hard-codes the instruction's examples passed "
                    f"{d.get('cheat_passed', '?')} of your {d.get('f2p', '?')} tests. Most of your tests must use "
                    "inputs and expected results beyond the instruction's examples (derive them from the "
                    "requirements), so that such a hack fails most of them; keep a few example-based tests.")
            elif gate.gate == "leakage":
                return None  # a spec problem, not a test problem
        tests = self.author("test_author", bundle.spec, "Strengthen your tests. " + " ".join(notes) +
                            " Keep every test faithful to the specification.")
        if not tests.test_files:
            self._note(bundle, "repair", "the test author produced no test file")
            return None
        # Stronger tests can expose a reference bug, so they go through the same consensus as the first
        # round (base fails, reference passes, regressions green; disagreements go to the arbiter).
        cons = self.consensus(bundle.spec, RoleOutput(patch=bundle.solution_patch), tests)
        if cons.status != "agreed":
            self._note(bundle, "repair", cons.reason or "no agreement", rulings=cons.rulings)
            return None
        meta = {**bundle.metadata, "test_repairs": bundle.metadata.get("test_repairs", 0) + 1,
                "repair_rulings": bundle.metadata.get("repair_rulings", 0) + len(cons.rulings)}
        return TaskBundle(bundle.slug, bundle.card, cons.spec, cons.solution_patch, cons.test_files, cons.f2p,
                          bundle.p2p, meta)

    def _note(self, bundle: TaskBundle, stage: str, reason: str, **extra) -> None:
        """Append a diagnostic line to runs/<id>/notes.jsonl (why a step gave up)."""
        line = {"candidate": bundle.card.seed_id, "slug": bundle.slug, "stage": stage, "reason": reason, **extra}
        with open(self.run_dir / "notes.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(line) + "\n")

    def package(self, bundle: TaskBundle) -> Path:
        return write_task(bundle, self.profile, self.run_dir / "tasks")

    def harbor_matrix(self, task_dir) -> dict:
        jobs = self.workdir / "harbor" / Path(task_dir).name
        return {
            "nop": run_harbor(Path(task_dir), "nop", jobs, k=3).rewards,
            "oracle": run_harbor(Path(task_dir), "oracle", jobs, k=3).rewards,
        }

    def quality(self, task_dir, bundle: TaskBundle) -> list[GateResult]:
        task_dir = Path(task_dir)
        solvers = [self.models["solver_a"], self.models["solver_b"]]
        solver = solver_gate(task_dir, solvers, self.workdir / "solvers" / task_dir.name, bundle=bundle,
                             judge_fn=make_llm_judge(self.llm, bundle), settings_fn=model_settings)
        for model, trial_dirs in solver.details.get("trial_dirs", {}).items():
            self._track("agent:solver", model, [Path(d) for d in trial_dirs])
        # `harbor check` is not run: in Harbor 0.25 its evaluator trial fails to download the verifier
        # directory with the terminus-2 agent (see docs/technical.md, Limitations).
        lint = lint_gate(task_dir)
        # record what we learned in the package itself (metadata only; graded files are unchanged)
        bundle.metadata.update({
            "difficulty": solver.details.get("difficulty"),
            "solver_rewards": {m.split("/")[-1]: r for m, r in solver.details.get("rewards", {}).items()},
        })
        write_task(bundle, self.profile, self.run_dir / "tasks")
        return [lint, solver]

    def diversity(self, bundles):
        return measure(bundles, self.base)

    RETIRED_METADATA = ("harbor_check",)

    def ship(self, task_dir, slug, bundle: TaskBundle | None = None) -> Path:
        """Shipped packages are rendered from the validated bundle by the current (deterministic) packager,
        so a resumed run ships with today's naming and metadata; `validate` then re-checks the shipped files.
        Without a bundle the run's package is copied as is."""
        if bundle is None:
            dest = self.ship_dir / Path(task_dir).name
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(task_dir, dest)
            return dest
        meta = {k: v for k, v in bundle.metadata.items() if k not in self.RETIRED_METADATA}
        clean = TaskBundle(bundle.slug, bundle.card, bundle.spec, bundle.solution_patch, bundle.test_files,
                           bundle.f2p, bundle.p2p, meta)
        return write_task(clean, self.profile, self.ship_dir)

    def cost(self) -> dict:
        return {"anthropic": round(self.llm.spent("anthropic"), 4), "azure": round(self.llm.spent("azure"), 4)}


def load_models(path: Path) -> dict:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return {
        "implementer": data["implementer"], "test_author": data["test_author"],
        "solver_a": data["solver_a"], "solver_b": data["solver_b"],
        "checker": data.get("checker", data["implementer"]),
        "direct_anthropic": data["direct"]["anthropic"], "direct_azure": data["direct"]["azure"],
    }
