"""Key-free validation of shipped task packages: Harbor nop/oracle (repeated), mechanical mutation,
leakage and Harbor lint — no LLM calls, so judges can re-run it as-is."""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path

from crosscheck.adapters import get_adapter
from crosscheck.gates.harbor_checks import lint_gate
from crosscheck.gates.leakage import leakage_gate
from crosscheck.gates.mutation import mutation_gate, rescore_with_equivalents
from crosscheck.harbor_runner import run_harbor
from crosscheck.models import FeatureCard, GateResult, RepoProfile, Requirement, SpecDoc, TaskBundle
from crosscheck.repo import ensure_checkout

_SECTIONS = {"Context": "context", "Requirements": "requirements", "Interface": "interface",
             "Examples (normative)": "examples", "Out of scope": "out_of_scope", "Graded files": "grading"}


def parse_instruction(markdown: str, slug: str) -> SpecDoc:
    """Inverse of SpecDoc.render()."""
    lines = markdown.splitlines()
    title = lines[0].removeprefix("# ").strip()
    sections: dict[str, list[str]] = {}
    current = None
    for line in lines[1:]:
        heading = line.removeprefix("## ").strip() if line.startswith("## ") else None
        if heading in _SECTIONS:
            current = _SECTIONS[heading]
            sections[current] = []
        elif current:
            sections[current].append(line)
    requirements: list[Requirement] = []
    for line in "\n".join(sections.get("requirements", [])).strip().splitlines():
        match = re.match(r"^(R\d+)\. (.*)$", line)
        if match:
            requirements.append(Requirement(match.group(1), match.group(2)))
        elif requirements:
            requirements[-1] = Requirement(requirements[-1].rid, requirements[-1].text + "\n" + line)
    text = {k: "\n".join(v).strip() for k, v in sections.items()}
    return SpecDoc(slug, title, text.get("context", ""), requirements, text.get("interface", ""),
                   text.get("examples", ""), text.get("out_of_scope", ""), text.get("grading", ""))


def bundle_from_task_dir(task_dir: Path, test_dir: str = "tests", adapter=None) -> TaskBundle:
    task_dir = Path(task_dir)
    is_feature_test = (adapter or get_adapter("pytest")).is_feature_test
    config = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
    meta = config.get("metadata", {})
    slug = config["task"]["name"].split("/", 1)[1].split("-", 1)[1]
    tests = task_dir / "tests"
    spec = parse_instruction((task_dir / "instruction.md").read_text(encoding="utf-8"), slug)
    card = FeatureCard(slug, str(meta.get("seed_issue", "")), spec.title, "", meta.get("category", "interaction"),
                       frozenset(meta.get("modules", [])), frozenset(), "M")
    return TaskBundle(
        slug=slug, card=card, spec=spec,
        solution_patch=(task_dir / "solution" / "solution.patch").read_text(encoding="utf-8"),
        test_files={f"{test_dir}/{p.name}": p.read_text(encoding="utf-8") for p in sorted(tests.iterdir())
                    if p.is_file() and is_feature_test(f"{test_dir}/{p.name}", test_dir)},
        f2p=json.loads((tests / "fail_to_pass.json").read_text(encoding="utf-8")),
        p2p=json.loads((tests / "pass_to_pass.json").read_text(encoding="utf-8")),
        metadata=meta,
    )


@dataclass
class ValidationReport:
    task: str
    nop: list[float | None]
    oracle: list[float | None]
    gates: list[GateResult] = field(default_factory=list)
    ok: bool = False

    @classmethod
    def build(cls, task: str, nop, oracle, gates: list[GateResult]) -> "ValidationReport":
        ok = (bool(nop) and all(r == 0.0 for r in nop) and bool(oracle) and all(r == 1.0 for r in oracle)
              and all(g.passed for g in gates))
        return cls(task, list(nop), list(oracle), gates, ok)

    def to_json(self) -> dict:
        return {**asdict(self), "gates": [asdict(g) for g in self.gates]}


def validate_task(task_dir: Path, out_dir: Path, profile: RepoProfile, sandbox, repos_root: Path,
                  repeats: int = 3) -> ValidationReport:
    task_dir, out_dir = Path(task_dir), Path(out_dir)
    jobs = out_dir / "harbor" / task_dir.name
    nop = run_harbor(task_dir, "nop", jobs, k=repeats).rewards
    oracle = run_harbor(task_dir, "oracle", jobs, k=repeats).rewards
    bundle = bundle_from_task_dir(task_dir, profile.test_dir, sandbox.adapter)
    mutation = mutation_gate(bundle, sandbox, ensure_checkout(profile, repos_root))
    equivalent = int(bundle.metadata.get("mutation_equivalent", 0) or 0)
    if equivalent and not mutation.passed:
        mutation = rescore_with_equivalents(mutation, equivalent)
    report = ValidationReport.build(task_dir.name, nop, oracle, [mutation, leakage_gate(bundle), lint_gate(task_dir)])
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{task_dir.name}.json").write_text(json.dumps(report.to_json(), indent=2), encoding="utf-8")
    return report
