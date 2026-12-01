"""Novelty and scope guard: an LLM judge plus deterministic symbol checks on the base commit and upstream main."""

from __future__ import annotations

from dataclasses import dataclass, field

from triadforge.models import Seed
from triadforge.prompts import load_prompt
from triadforge.stages.surface import SurfaceMap

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": ["feature", "bug", "docs", "refactor", "other"]},
        "scope_ok": {"type": "boolean"},
        "already_exists": {"type": "boolean"},
        "evidence": {"type": "string"},
        "proposed_names": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["kind", "scope_ok", "already_exists", "evidence", "proposed_names"],
    "additionalProperties": False,
}


@dataclass
class NoveltyVerdict:
    novel: bool
    reasons: list[str] = field(default_factory=list)
    proposed_names: list[str] = field(default_factory=list)
    kind: str = "feature"


def check_novelty(
    seed: Seed,
    base_surface: SurfaceMap,
    main_surface: SurfaceMap,
    llm,
    *,
    repo: str = "pallets/click",
    tag: str = "8.5.1",
    model: str = "claude-opus-5-5",
) -> NoveltyVerdict:
    response = llm.complete(
        role="novelty_judge",
        provider="anthropic",
        model=model,
        system=load_prompt("novelty_judge").format(repo=repo, tag=tag, surface=base_surface.to_prompt()),
        user=f"Candidate: {seed.title}\n\n{seed.body}",
        schema=JUDGE_SCHEMA,
        effort="medium",
    )
    judge = response.data
    reasons: list[str] = []
    if judge["kind"] != "feature":
        reasons.append(f"not a feature request (judged: {judge['kind']})")
    if not judge["scope_ok"]:
        reasons.append(f"out of scope: {judge['evidence']}")
    if judge["already_exists"]:
        reasons.append(f"already exists: {judge['evidence']}")
    for name in judge["proposed_names"]:
        if base_surface.has_symbol(name):
            reasons.append(f"symbol {name} already exists at the base commit")
        elif main_surface.has_symbol(name):
            reasons.append(f"symbol {name} already exists on upstream main")
    return NoveltyVerdict(not reasons, reasons, list(judge["proposed_names"]), judge["kind"])
