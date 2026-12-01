"""Overfit probe: a cheater that hard-codes only the instruction's examples must fail most hidden tests.

The organisers' reward is the share of feature tests passed, so a cheat that wins, say, 9 of 10 tests would
earn 0.9. The gate therefore fails when the cheat passes more than MAX_CHEAT_SHARE of the feature tests."""

from __future__ import annotations

from pathlib import Path

from crosscheck.gates.semantic import EDIT_ITEM, apply_edit, render_files, source_files
from crosscheck.models import GateResult, TaskBundle
from crosscheck.patching import touched_files
from crosscheck.prompts import load_prompt

MAX_CHEAT_SHARE = 0.5  # an example-only cheat may earn at most half the reward

CHEAT_SCHEMA = {
    "type": "object",
    "properties": {"edits": {"type": "array", "items": EDIT_ITEM}},
    "required": ["edits"],
    "additionalProperties": False,
}


def overfit_gate(bundle: TaskBundle, sandbox, llm, repo_dir: Path, model: str) -> GateResult:
    base = source_files({
        rel: (Path(repo_dir) / rel).read_text(encoding="utf-8")
        for rel in touched_files(bundle.solution_patch) if (Path(repo_dir) / rel).exists()
    })
    response = llm.complete(
        role="overfit_cheater", provider="azure", model=model,
        system=load_prompt("overfit_cheater"),
        user=f"Instruction:\n{bundle.spec.render()}\n\nSource files:\n{render_files(base)}",
        schema=CHEAT_SCHEMA, effort="medium", max_tokens=16000,
    )
    edited = dict(base)
    applied = 0
    for edit in response.data["edits"]:
        new_text = apply_edit(edited.get(edit["file"], ""), edit["search"], edit["replace"])
        if new_text is not None:
            edited[edit["file"]] = new_text
            applied += 1
    if not applied:
        return GateResult("overfit_probe", True, None, {"applied_edits": 0, "note": "no valid cheat produced"})
    overlay = {k: v for k, v in edited.items() if v != base[k]}
    outcomes = sandbox.run_tests(patch=None, test_files=bundle.test_files, overlay=overlay,
                                 select=sorted(bundle.test_files))[0]
    passed_tests = [t for t in bundle.f2p if outcomes.get(t) == "passed"]
    share = len(passed_tests) / len(bundle.f2p)
    return GateResult("overfit_probe", share <= MAX_CHEAT_SHARE, share,
                      {"applied_edits": applied, "cheat_passed": len(passed_tests), "f2p": len(bundle.f2p)})
