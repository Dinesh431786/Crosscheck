"""Write a TaskBundle as a Harbor 0.25 task package (spec §5.10)."""

from __future__ import annotations

import json
import shutil
from importlib.resources import files
from pathlib import Path

import tomli_w
from jinja2 import Environment, FileSystemLoader, StrictUndefined

from crosscheck import __version__
from crosscheck.adapters import get_adapter
from crosscheck.models import RepoProfile, TaskBundle

TEMPLATES = Path(str(files("crosscheck") / "templates"))


def _jinja() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(TEMPLATES)),
        undefined=StrictUndefined,
        keep_trailing_newline=True,
        autoescape=False,
    )


def image_context(profile: RepoProfile, task_name: str, score: bool = True) -> dict:
    """Template variables shared by the task package and the Docker sandbox."""
    adapter = get_adapter(profile.adapter)
    return {
        "base_image": profile.base_image,
        "url": profile.url,
        "tag": profile.tag,
        "commit": profile.commit,
        "install_cmds": profile.install_cmds,
        "test_dir": profile.test_dir,
        "test_config": profile.test_config,
        "test_deps": profile.test_deps,
        "system_packages": profile.system_packages,
        "env": profile.env,
        "task_name": task_name,
        "test_command": adapter.test_command(profile.test_dir, profile.test_config),
        "outcomes_path": adapter.outcomes_path(),
        "verifier_setup": adapter.verifier_setup(),
        "pristine_readonly": list(adapter.pristine_readonly),
        "graded_paths": profile.graded_paths,
        "install_user": profile.install_user,
        "setup_cmds": profile.setup_cmds,
        "grade_setup_cmds": profile.grade_setup_cmds,
        "full_run": True,
        "score": score,
    }


def render_template(name: str, ctx: dict) -> str:
    return _jinja().get_template(name).render(ctx)


def write_text_lf(path: Path, text: str) -> None:
    _write(path, text)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _drop_none(value):
    """TOML has no null: remove None values at every depth."""
    if isinstance(value, dict):
        return {k: _drop_none(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_drop_none(v) for v in value if v is not None]
    return value


def task_config(bundle: TaskBundle, profile: RepoProfile) -> dict:
    metadata = {
        "repo": profile.url,
        "base_tag": profile.tag,
        "base_commit": profile.commit,
        "license": profile.license,
        "language": profile.language,
        "category": bundle.card.category,
        "modules": sorted(bundle.card.modules),
        "factory": f"crosscheck {__version__}",
        **_drop_none(bundle.metadata),
    }
    return {
        "schema_version": "1.4",
        "artifacts": ([{"source": "/app", "exclude": list(profile.artifact_exclude)}]
                      if profile.artifact_exclude else ["/app"]),
        "task": {
            "name": f"crosscheck/{profile.name}-{bundle.slug}",
            "description": bundle.spec.title,
            "keywords": ["feature-development", profile.name, bundle.card.category],
        },
        "metadata": metadata,
        "verifier": {"environment_mode": "separate", "network_mode": "no-network", "timeout_sec": 600.0},
        "agent": {"user": "agent", "timeout_sec": 1800.0},
        "environment": {"build_timeout_sec": 900.0, "cpus": profile.task_cpus,
                        "memory_mb": profile.task_memory_mb},
    }


def write_task(bundle: TaskBundle, profile: RepoProfile, out_root: Path) -> Path:
    task_dir = Path(out_root) / f"{profile.name}-{bundle.slug}"
    if task_dir.exists():
        shutil.rmtree(task_dir)
    ctx = image_context(profile, task_name=f"{profile.name}-{bundle.slug}", score=True)

    _write(task_dir / "instruction.md", bundle.spec.render())
    _write(task_dir / "task.toml", tomli_w.dumps(task_config(bundle, profile)))
    _write(task_dir / "environment" / "Dockerfile", render_template("environment/Dockerfile.j2", ctx))

    _write(task_dir / "solution" / "solve.sh", (TEMPLATES / "solution" / "solve.sh").read_text(encoding="utf-8"))
    _write(task_dir / "solution" / "solution.patch", bundle.solution_patch)

    tests = task_dir / "tests"
    _write(tests / "Dockerfile", render_template("tests/Dockerfile.j2", ctx))
    _write(tests / "test.sh", render_template(get_adapter(profile.adapter).verifier_template, ctx))
    for name, content in get_adapter(profile.adapter).support_files().items():
        _write(tests / name, content)
    _write(tests / "fail_to_pass.json", json.dumps(bundle.f2p, indent=2) + "\n")
    _write(tests / "pass_to_pass.json", json.dumps(bundle.p2p, indent=2) + "\n")
    for rel_path, content in bundle.test_files.items():
        _write(tests / Path(rel_path).name, content)
    return task_dir
