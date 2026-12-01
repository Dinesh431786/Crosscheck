"""S4 — blind authoring. Each role runs as Harbor's terminus-2 agent inside a throwaway draft task
whose container holds only the base repository and the spec; isolation is enforced by what exists
in the container, not by prompt instructions. The agent's work is captured as a diff."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import tomli_w

from triadforge.harbor_runner import run_harbor
from triadforge.models import RepoProfile, SpecDoc
from triadforge.package import image_context, render_template, write_text_lf
from triadforge.prompts import load_prompt

Role = Literal["implementer", "test_author"]

_DIFF_TEST_SH = """#!/bin/bash
# Draft task: capture the agent's work as a diff against the base commit.
set -uo pipefail
mkdir -p /logs/verifier
cd /app
git add -A
git diff --cached base > /logs/verifier/agent.patch
echo 1 > /logs/verifier/reward.txt
"""

_JUNK = re.compile(r"(__pycache__|\.pytest_cache|\.egg-info|\.pyc$)")


@dataclass
class RoleOutput:
    patch: str
    test_files: dict[str, str] = field(default_factory=dict)
    trial_dir: Path | None = None
    raw_patch: str = ""


def feature_test_path(spec: SpecDoc, test_dir: str = "tests") -> str:
    return f"{test_dir}/test_tf_{spec.slug.replace('-', '_')}.py"


def _chunks(diff: str) -> list[str]:
    parts = re.split(r"(?m)^(?=diff --git )", diff)
    return [p for p in parts if p.startswith("diff --git ")]


def _path(chunk: str) -> str:
    match = re.match(r"diff --git a/(\S+) b/(\S+)", chunk)
    return match.group(2) if match else ""


def _new_file_content(chunk: str) -> str:
    lines = []
    in_hunk = False
    for line in chunk.splitlines():
        if line.startswith("@@"):
            in_hunk = True
        elif in_hunk and line.startswith("+"):
            lines.append(line[1:])
    return "\n".join(lines) + "\n"


def split_patch(diff: str, test_dir: str) -> tuple[str, dict[str, str]]:
    """Split an agent diff into (source patch, new test_tf_* files). Edits to existing tests are dropped."""
    source, tests = [], {}
    for chunk in _chunks(diff):
        path = _path(chunk)
        if not path or _JUNK.search(path):
            continue
        if path.startswith(f"{test_dir}/"):
            if "\nnew file mode" in chunk and Path(path).name.startswith("test_tf_") and path.endswith(".py"):
                tests[path] = _new_file_content(chunk)
            continue
        source.append(chunk)
    return "".join(source), tests


def write_draft_task(role: Role, spec: SpecDoc, profile: RepoProfile, out_root: Path,
                     repo: str = "pallets/click", feedback: str = "") -> Path:
    draft = Path(out_root) / f"draft-{role}-{spec.slug}"
    if draft.exists():
        import shutil

        shutil.rmtree(draft)
    ctx = image_context(profile, task_name=draft.name)
    prompt = load_prompt(role).format(
        repo=repo, tag=profile.tag, spec=spec.render(), test_dir=profile.test_dir,
        test_path=feature_test_path(spec, profile.test_dir),
    )
    if feedback:
        prompt += f"\n\n## Feedback on your previous attempt\n\n{feedback.strip()}\n"
    dockerfile = render_template("environment/Dockerfile.j2", ctx)
    if profile.test_deps:  # drafts may run the suite; final task images never contain test deps
        dockerfile += f"\nRUN pip install {' '.join(profile.test_deps)}\n"
    config = {
        "schema_version": "1.4",
        "task": {"name": f"triadforge-draft/{role}-{spec.slug}"},
        "metadata": {"draft": True, "role": role},
        "verifier": {"timeout_sec": 300.0},
        "agent": {"user": "agent", "timeout_sec": 2400.0},
        "environment": {"build_timeout_sec": 900.0, "cpus": 2, "memory_mb": 4096},
    }
    write_text_lf(draft / "instruction.md", prompt)
    write_text_lf(draft / "task.toml", tomli_w.dumps(config))
    write_text_lf(draft / "environment" / "Dockerfile", dockerfile)
    write_text_lf(draft / "tests" / "test.sh", _DIFF_TEST_SH)
    return draft


def model_settings(model: str) -> tuple[dict[str, str], dict[str, str]]:
    """(extra env, terminus-2 agent kwargs) for a LiteLLM model string."""
    if model.startswith("openai/") and os.environ.get("AZURE_OPENAI_ENDPOINT"):
        return ({"OPENAI_API_KEY": os.environ["AZURE_OPENAI_API_KEY"]},
                {"api_base": os.environ["AZURE_OPENAI_ENDPOINT"]})
    return {}, {}


def run_role(role: Role, spec: SpecDoc, profile: RepoProfile, model: str, work: Path,
             max_turns: int = 80, feedback: str = "") -> RoleOutput:
    draft = write_draft_task(role, spec, profile, Path(work) / "drafts", feedback=feedback)
    env, kwargs = model_settings(model)
    kwargs = {"max_turns": str(max_turns), **kwargs}
    run = run_harbor(draft, "terminus-2", Path(work) / "jobs", model=model, env=env, agent_kwargs=kwargs)
    trial = run.trial_dirs[0] if run.trial_dirs else None
    patch_file = trial / "verifier" / "agent.patch" if trial else None
    raw = patch_file.read_text(encoding="utf-8") if patch_file and patch_file.exists() else ""
    source, tests = split_patch(raw, profile.test_dir)
    return RoleOutput(patch=source, test_files=tests, trial_dir=trial, raw_patch=raw)
