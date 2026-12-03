"""Semantic mutants: GPT writes plausible-but-wrong variants of the reference; every valid one must be caught."""

from __future__ import annotations

from pathlib import Path

from crosscheck.languages import CODE_SUFFIXES, is_test_path
from crosscheck.models import GateResult, TaskBundle
from crosscheck.patching import patched_files
from crosscheck.prompts import load_prompt

EDIT_ITEM = {
    "type": "object",
    "properties": {
        "description": {"type": "string"},
        "file": {"type": "string"},
        "search": {"type": "string"},
        "replace": {"type": "string"},
    },
    "required": ["description", "file", "search", "replace"],
    "additionalProperties": False,
}
VARIANTS_SCHEMA = {
    "type": "object",
    "properties": {"variants": {"type": "array", "items": EDIT_ITEM}},
    "required": ["variants"],
    "additionalProperties": False,
}


def apply_edit(text: str, search: str, replace: str) -> str | None:
    """Apply a search/replace edit only when `search` occurs exactly once."""
    if not search or text.count(search) != 1:
        return None
    return text.replace(search, replace, 1)


def source_files(files: dict[str, str], suffixes: tuple[str, ...] = CODE_SUFFIXES) -> dict[str, str]:
    """The product source files among `files` (any supported language by default); test files are left out."""
    return {k: v for k, v in files.items() if k.endswith(suffixes) and not is_test_path(k)}


def render_files(files: dict[str, str]) -> str:
    return "\n\n".join(f"# ===== file: {path} =====\n{text}" for path, text in sorted(files.items()))


def semantic_gate(bundle: TaskBundle, sandbox, llm, repo_dir: Path, model: str, n: int = 3) -> GateResult:
    files = source_files(patched_files(repo_dir, bundle.solution_patch))
    response = llm.complete(
        role="semantic_mutants", provider="azure", model=model,
        system=load_prompt("semantic_mutants").format(n=n),
        user=f"Specification:\n{bundle.spec.render()}\n\nReference patch:\n{bundle.solution_patch}\n\n"
             f"Current files (with the reference applied):\n{render_files(files)}",
        schema=VARIANTS_SCHEMA, effort="medium", max_tokens=16000,
    )
    killed, survivors, invalid = [], [], 0
    for variant in response.data["variants"][:n]:
        new_text = apply_edit(files.get(variant["file"], ""), variant["search"], variant["replace"])
        if new_text is None:
            invalid += 1
            continue
        outcomes = sandbox.run_tests(patch=bundle.solution_patch, test_files=bundle.test_files,
                                     overlay={variant["file"]: new_text}, select=sorted(bundle.test_files))[0]
        caught = any(outcomes.get(t) != "passed" for t in bundle.f2p)
        (killed if caught else survivors).append({"description": variant["description"], "file": variant["file"]})
    valid = len(killed) + len(survivors)
    score = len(killed) / valid if valid else None
    return GateResult("semantic_mutants", bool(valid) and not survivors, score,
                      {"valid": valid, "killed": len(killed), "invalid": invalid, "survivors": survivors})
