"""Fast Docker sandbox for gates: same images and grading logic as the task packages."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import uuid
from pathlib import Path

from crosscheck.adapters import get_adapter
from crosscheck.models import RepoProfile
from crosscheck.package import image_context, render_template, write_text_lf
from crosscheck.reward import load_outcomes

_PREPARE = """#!/bin/bash
set -euo pipefail
cd /app
{apply}
{overlay}
{feature}
set +e
{extra}
# the test run is time-limited, like Harbor's verifier: a hang (e.g. an infinite-loop mutant) ends the
# run with no outcomes for the unfinished tests, which then count as not passed
timeout -k 10 {run_timeout} bash /in/run.sh
cp {outcomes} /out/outcomes.jsonl 2>/dev/null
cp /logs/verifier/pytest.log /out/pytest.log 2>/dev/null
exit 0
"""


class SandboxError(RuntimeError):
    pass


class Sandbox:
    def __init__(self, profile: RepoProfile, workdir: Path, docker: str = "docker", run_timeout: int = 600):
        self.profile = profile
        self.workdir = Path(workdir)
        self.docker = docker
        self.run_timeout = run_timeout  # seconds per test run inside the container (the verifier allows 600)
        self.adapter = get_adapter(profile.adapter)
        tag = profile.commit[:12]
        self.env_tag = f"crosscheck/{profile.name}-env:{tag}"
        self.verifier_tag = f"crosscheck/{profile.name}-verifier:{tag}"
        self.last_logs: list[Path] = []  # pytest.log of each run in the most recent run_tests call

    def _image_exists(self, tag: str) -> bool:
        return subprocess.run([self.docker, "image", "inspect", tag], capture_output=True).returncode == 0

    def _build(self, tag: str, context: Path) -> None:
        proc = subprocess.run([self.docker, "build", "-q", "-t", tag, str(context)], capture_output=True, text=True)
        if proc.returncode != 0:
            raise SandboxError(f"docker build {tag} failed:\n{proc.stderr[-4000:]}")

    def ensure_images(self) -> tuple[str, str]:
        """Build (or reuse) the env and verifier images; tags include a hash of the build inputs."""
        ctx = image_context(self.profile, task_name="sandbox", score=False)
        env_files = {"Dockerfile": render_template("environment/Dockerfile.j2", ctx)}
        verifier_files = {
            "Dockerfile": render_template("tests/Dockerfile.j2", ctx),
            "runner.sh": render_template("tests/test.sh.j2", ctx),
            **self.adapter.support_files(),
        }
        self.env_tag = self._tagged(f"crosscheck/{self.profile.name}-env", env_files)
        self.verifier_tag = self._tagged(f"crosscheck/{self.profile.name}-verifier", verifier_files)
        for tag, name, build_files in ((self.env_tag, "env", env_files), (self.verifier_tag, "verifier", verifier_files)):
            if self._image_exists(tag):
                continue
            context = self.workdir / "images" / name
            for file_name, content in build_files.items():
                write_text_lf(context / file_name, content)
            self._build(tag, context)
        return self.env_tag, self.verifier_tag

    def _tagged(self, repo: str, build_files: dict[str, str]) -> str:
        digest = hashlib.sha256()
        for name in sorted(build_files):
            digest.update(name.encode() + b"\0" + build_files[name].encode() + b"\0")
        return f"{repo}:{self.profile.commit[:12]}-{digest.hexdigest()[:10]}"

    def run_tests(
        self,
        *,
        patch: str | None,
        test_files: dict[str, str],
        overlay: dict[str, str] | None = None,
        runs: int = 1,
        extra_shell: str = "",
        select: list[str] | None = None,
    ) -> list[dict[str, str]]:
        """Apply patch + overlay, add feature tests, run the suite `runs` times; return outcomes per run.
        With `select`, only those repo-relative test files run (fast path for mutation testing)."""
        if select:
            exports = " ".join(f"{k}={v}" for k, v in self.profile.env.items())
            run_cmd = (
                "mkdir -p /logs/verifier && "
                f'cp /tests/test_tf_*.py "/app/{self.profile.test_dir}/" 2>/dev/null; '
                f"export PYTHONPATH=/tests TF_REPORT={self.adapter.outcomes_path()} {exports}; "
                f"{self.adapter.select_command(select, self.profile.test_dir, self.profile.test_config)}"
                " > /logs/verifier/pytest.log 2>&1"
            )
        else:
            run_cmd = "bash /tests/runner.sh > /out/runner.log 2>&1"
        self.ensure_images()
        results = []
        self.last_logs = []
        for _ in range(runs):
            run_dir = self.workdir / "runs" / uuid.uuid4().hex[:12]
            in_dir, out_dir = run_dir / "in", run_dir / "out"
            in_dir.mkdir(parents=True)
            out_dir.mkdir(parents=True)
            if patch:
                write_text_lf(in_dir / "solution.patch", patch)
            for rel, content in (overlay or {}).items():
                write_text_lf(in_dir / "overlay" / rel, content)
            for rel, content in test_files.items():
                write_text_lf(in_dir / "feature" / Path(rel).name, content)
            write_text_lf(in_dir / "run.sh", f"#!/bin/bash\n{run_cmd}\n")
            write_text_lf(
                in_dir / "prepare.sh",
                _PREPARE.format(
                    apply="git apply /in/solution.patch" if patch else "",
                    overlay="cp -a /in/overlay/. /app/" if overlay else "",
                    feature="cp /in/feature/*.py /tests/" if test_files else "",
                    extra=extra_shell,
                    run_timeout=self.run_timeout,
                    outcomes=self.adapter.outcomes_path(),
                ),
            )
            name = f"crosscheck-sb-{run_dir.name}"
            try:
                proc = subprocess.run(
                    [self.docker, "run", "--rm", "--name", name, "--network", "none",
                     "-v", f"{in_dir}:/in:ro", "-v", f"{out_dir}:/out", self.verifier_tag, "bash", "/in/prepare.sh"],
                    capture_output=True, text=True, timeout=self.run_timeout + 120,  # backs up the inner limit
                )
            except subprocess.TimeoutExpired:
                # killing the docker client does not stop the container; remove it, count nothing as passed
                subprocess.run([self.docker, "rm", "-f", name], capture_output=True)
                proc = None
            if proc is not None and proc.returncode != 0:
                raise SandboxError(f"sandbox run failed ({proc.returncode}):\n{proc.stderr[-4000:]}")
            results.append(load_outcomes(out_dir / "outcomes.jsonl") if proc is not None else {})
            self.last_logs.append(out_dir / "pytest.log")
            shutil.rmtree(in_dir, ignore_errors=True)
        return results
