"""S3 — spec author (Claude): feature card + seed + full source -> instruction.md (SpecDoc)."""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from pathlib import Path

from crosscheck.languages import PY_SUFFIXES, source_paths
from crosscheck.llm.client import LLMOutputError
from crosscheck.models import FeatureCard, Requirement, Seed, SpecDoc
from crosscheck.prompts import load_prompt

SPEC_SCHEMA = {
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "title": {"type": "string"},
        "context": {"type": "string"},
        "requirements": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"rid": {"type": "string"}, "text": {"type": "string"}},
                "required": ["rid", "text"],
                "additionalProperties": False,
            },
        },
        "interface": {"type": "string"},
        "examples": {"type": "string"},
        "out_of_scope": {"type": "string"},
    },
    "required": ["slug", "title", "context", "requirements", "interface", "examples", "out_of_scope"],
    "additionalProperties": False,
}

_FENCE = re.compile(r"```[a-zA-Z]*\n(.*?)```", re.S)


def source_text(repo_dir: Path, src_roots: list[str], suffixes: tuple[str, ...] = PY_SUFFIXES,
                exclude: list[str] | tuple[str, ...] = ()) -> str:
    parts = []
    for root in src_roots:
        for path in source_paths(repo_dir, root, suffixes, exclude):
            rel = path.relative_to(repo_dir).as_posix()
            parts.append(f"# ===== file: {rel} =====\n{path.read_text(encoding='utf-8')}")
    return "\n\n".join(parts)


def _slugify(text: str) -> str:
    words = re.findall(r"[a-z0-9]+", text.lower())[:5]
    return "-".join(words) or "feature"


def _has_implementation(text: str) -> bool:
    """A fenced block that defines an undecorated function with a body longer than 3 lines counts as
    leaked code. Decorated functions are the user's own commands/callbacks, i.e. usage examples."""
    for block in _FENCE.findall(text):
        lines = block.splitlines()
        for i, line in enumerate(lines):
            decorated = i > 0 and lines[i - 1].lstrip().startswith("@")
            if not decorated and re.match(r"\s*(async\s+)?def\s+\w+\(.*\):\s*$", line):
                indent = len(line) - len(line.lstrip())
                body = [l for l in lines[i + 1:] if l.strip() and len(l) - len(l.lstrip()) > indent]
                if len(body) > 3:
                    return True
    return False


def _to_spec(data: dict, slug: str | None = None) -> SpecDoc:
    rids = [r["rid"].strip() for r in data["requirements"]]
    expected = [f"R{i}" for i in range(1, len(rids) + 1)]
    if not rids or rids != expected:
        raise LLMOutputError(f"requirement ids must be R1..R{len(rids)} in order, got {rids}")
    for field in ("examples", "interface"):
        if _has_implementation(data[field]):
            raise LLMOutputError(f"spec {field} contains implementation code")
    return SpecDoc(
        slug=slug or _slugify(data["slug"]),
        title=data["title"].strip(),
        context=data["context"].strip(),
        requirements=[Requirement(rid, r["text"].strip()) for rid, r in zip(rids, data["requirements"])],
        interface=data["interface"].strip(),
        examples=data["examples"].strip(),
        out_of_scope=data["out_of_scope"].strip(),
    )


def _system(src_text: str, repo: str, tag: str) -> str:
    return load_prompt("spec_author").format(repo=repo, tag=tag, source=src_text)


def write_spec(
    card: FeatureCard, seed: Seed, surface, src_text: str, llm, *,
    repo: str = "pallets/click", tag: str = "8.5.1", model: str = "claude-opus-5-5",
) -> SpecDoc:
    user = (
        f"Feature card\n- title: {card.title}\n- summary: {card.summary}\n- category: {card.category}\n"
        f"- likely modules: {', '.join(sorted(card.modules))}\n"
        f"- must interact with: {', '.join(sorted(card.interacts_with)) or 'n/a'}\n\n"
        f"Original request ({seed.url or seed.source}):\n{seed.title}\n\n{seed.body}\n\n"
        "Write the instruction."
    )
    return _complete_spec(llm, "spec_author", model, _system(src_text, repo, tag), user)


def _complete_spec(llm, role: str, model: str, system: str, user: str, slug: str | None = None) -> SpecDoc:
    """One retry with the validation error as feedback; a second invalid spec raises LLMOutputError."""
    response = llm.complete(role=role, provider="anthropic", model=model, system=system, user=user,
                            schema=SPEC_SCHEMA, effort="high", max_tokens=32000)
    try:
        return _to_spec(response.data, slug=slug)
    except LLMOutputError as exc:
        retry = (f"{user}\n\nYour previous answer was rejected: {exc}. Fix that and answer again. Examples and "
                 "the interface must show how a user calls the feature, never how it is implemented.")
        response = llm.complete(role=role, provider="anthropic", model=model, system=system, user=retry,
                                schema=SPEC_SCHEMA, effort="high", max_tokens=32000)
        return _to_spec(response.data, slug=slug)


def revise_spec(
    spec: SpecDoc, ruling: str, llm, *, src_text: str,
    repo: str = "pallets/click", tag: str = "8.5.1", model: str = "claude-opus-5-5",
) -> SpecDoc:
    current = json.dumps({**asdict(spec), "requirements": [asdict(r) for r in spec.requirements]}, indent=1)
    user = (
        "An independent implementer and an independent test author disagreed about this instruction. "
        "The arbiter's finding is below. Revise the instruction so the ambiguity is removed — keep the "
        "same feature, keep requirement numbering contiguous, and state the resolved behaviour "
        "explicitly.\n\n"
        f"Arbiter finding:\n{ruling}\n\nCurrent instruction (JSON):\n{current}"
    )
    return _complete_spec(llm, "spec_reviser", model, _system(src_text, repo, tag), user, slug=spec.slug)
