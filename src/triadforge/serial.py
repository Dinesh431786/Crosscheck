"""JSON (de)serialisation of stage outputs so runs can resume after an interruption."""

from __future__ import annotations

from dataclasses import asdict

from triadforge.models import FeatureCard, GateResult, Requirement, Seed, SpecDoc, TaskBundle
from triadforge.stages.authoring import RoleOutput
from triadforge.stages.consensus import ConsensusResult
from triadforge.stages.novelty import NoveltyVerdict


def seed_to(seed: Seed) -> dict:
    return asdict(seed)


def seed_from(d: dict) -> Seed:
    return Seed(**d)


def card_to(card: FeatureCard) -> dict:
    return {**asdict(card), "modules": sorted(card.modules), "interacts_with": sorted(card.interacts_with)}


def card_from(d: dict) -> FeatureCard:
    return FeatureCard(**{**d, "modules": frozenset(d["modules"]), "interacts_with": frozenset(d["interacts_with"])})


def spec_to(spec: SpecDoc) -> dict:
    return {**asdict(spec), "requirements": [asdict(r) for r in spec.requirements]}


def spec_from(d: dict) -> SpecDoc:
    return SpecDoc(**{**d, "requirements": [Requirement(**r) for r in d["requirements"]]})


def verdict_to(v: NoveltyVerdict) -> dict:
    return asdict(v)


def verdict_from(d: dict) -> NoveltyVerdict:
    return NoveltyVerdict(**d)


def role_to(r: RoleOutput) -> dict:
    return {"patch": r.patch, "test_files": r.test_files, "trial_dir": str(r.trial_dir) if r.trial_dir else None}


def role_from(d: dict) -> RoleOutput:
    return RoleOutput(patch=d["patch"], test_files=d["test_files"], trial_dir=d.get("trial_dir"))


def consensus_to(c: ConsensusResult) -> dict:
    return {**asdict(c), "spec": spec_to(c.spec) if c.spec else None}


def consensus_from(d: dict) -> ConsensusResult:
    return ConsensusResult(**{**d, "spec": spec_from(d["spec"]) if d.get("spec") else None})


def gate_to(g: GateResult) -> dict:
    return asdict(g)


def gate_from(d: dict) -> GateResult:
    return GateResult(**d)


def bundle_to(b: TaskBundle) -> dict:
    return {**asdict(b), "card": card_to(b.card), "spec": spec_to(b.spec)}


def bundle_from(d: dict) -> TaskBundle:
    return TaskBundle(**{**d, "card": card_from(d["card"]), "spec": spec_from(d["spec"])})
