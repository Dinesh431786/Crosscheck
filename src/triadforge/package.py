"""Write a TaskBundle as a Harbor 0.25 task package (spec §5.10)."""

from __future__ import annotations

import json
import shutil
from importlib.resources import files
from pathlib import Path

import tomli_w
from jinja2 import Environment, FileSystemLoader, StrictUndefined

from triadforge import __version__
from triadforge.models import RepoProfile, TaskBundle

TEMPLATES = Path(str(files("triadforge") / "templates"))


def _jinja() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(TEMPLATES)),
        undefined=StrictUndefined,
        keep_trailing_newline=True,
        autoescape=False,
    )


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def task_config(bundle: TaskBundle, profile: RepoProfile) -> dict:
    metadata = {
        "repo": profile.url,
        "base_tag": profile.tag,
        "base_commit": profile.commit,
        "license": profile.license,
        "language": profile.language,
        "category": bundle.card.category,
        "modules": sorted(bundle.card.modules),
        "factory": f"triadforge {__version__}",
        **{k: v for k, v in bundle.metadata.items() if v is not None},
    }
    return {
        "schema_version": "1.4",
        "artifacts": ["/app"],
        "task": {
            "name": f"triadforge/{profile.name}-{bundle.slug}",
            "description": bundle.spec.title,
            "keywords": ["feature-development", profile.name, bundle.card.category],
        },
        "metadata": metadata,
        "verifier": {"environment_mode": "separate", "network_mode": "no-network", "timeout_sec": 600.0},
        "agent": {"user": "agent", "timeout_sec": 1800.0},
        "environment": {"build_timeout_sec": 900.0, "cpus": 2, "memory_mb": 4096},
    }


def write_task(bundle: TaskBundle, profile: RepoProfile, out_root: Path) -> Path:
    task_dir = Path(out_root) / f"{profile.name}-{bundle.slug}"
    if task_dir.exists():
        shutil.rmtree(task_dir)
    env = _jinja()
    ctx = {
        "base_image": profile.base_image,
        "url": profile.url,
        "tag": profile.tag,
        "commit": profile.commit,
        "install_cmds": profile.install_cmds,
        "test_dir": profile.test_dir,
        "test_deps": profile.test_deps,
        "env": profile.env,
        "task_name": f"{profile.name}-{bundle.slug}",
    }

    _write(task_dir / "instruction.md", bundle.spec.render())
    _write(task_dir / "task.toml", tomli_w.dumps(task_config(bundle, profile)))
    _write(task_dir / "environment" / "Dockerfile", env.get_template("environment/Dockerfile.j2").render(ctx))

    _write(task_dir / "solution" / "solve.sh", (TEMPLATES / "solution" / "solve.sh").read_text(encoding="utf-8"))
    _write(task_dir / "solution" / "solution.patch", bundle.solution_patch)

    tests = task_dir / "tests"
    _write(tests / "Dockerfile", env.get_template("tests/Dockerfile.j2").render(ctx))
    _write(tests / "test.sh", env.get_template("tests/test.sh.j2").render(ctx))
    for helper in ("compute_reward.py", "tf_reportlog.py"):
        _write(tests / helper, (TEMPLATES / "tests" / helper).read_text(encoding="utf-8"))
    _write(tests / "fail_to_pass.json", json.dumps(bundle.f2p, indent=2) + "\n")
    _write(tests / "pass_to_pass.json", json.dumps(bundle.p2p, indent=2) + "\n")
    for rel_path, content in bundle.test_files.items():
        _write(tests / Path(rel_path).name, content)
    return task_dir
