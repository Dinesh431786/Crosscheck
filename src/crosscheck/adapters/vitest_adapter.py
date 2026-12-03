"""vitest adapter (TypeScript repositories such as zod): outcomes from a bundled vitest reporter.

Grading runs in a pristine checkout inside the verifier image (`/opt/pristine/app`) into which only the
agent's non-test source files under the profile's `graded_paths` are synced (see test_vitest.sh.j2), so a
planted vitest config, setup file, edited test or modified dependency is never loaded.
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path, PurePosixPath

_TEMPLATES = Path(str(files("crosscheck") / "templates" / "tests"))
REPORTER = "/tests/tf-vitest-reporter.mjs"


def _vitest(targets: str = "") -> str:
    return f"pnpm vitest run --reporter=default --reporter={REPORTER}" + (f" {targets}" if targets else "")


class VitestAdapter:
    name = "vitest"
    language = "typescript"
    runner = "vitest"
    source_suffixes = (".ts",)
    verifier_template = "tests/test_vitest.sh.j2"
    pristine_readonly = ("/opt/pristine/tests",)  # the pristine checkout stays writable: vitest runs in it

    def feature_test_path(self, test_dir: str, slug: str) -> str:
        return f"{test_dir}/tf-{slug}.test.ts"

    def is_feature_test(self, path: str, test_dir: str) -> bool:
        name = PurePosixPath(path).name
        return path.startswith(f"{test_dir.rstrip('/')}/") and name.startswith("tf-") and name.endswith(".test.ts")

    def test_command(self, test_dir: str, config: str | None = None) -> str:
        return _vitest()

    def select_command(self, paths: list[str], test_dir: str = "tests", config: str | None = None) -> str:
        return _vitest(" ".join(paths))

    def select_script(self, profile, paths: list[str]) -> str:
        """The verifier script itself (same sync into the pristine checkout), running only `paths` and
        without scoring; the sandbox reads the outcomes file."""
        from crosscheck.package import image_context, render_template

        ctx = image_context(profile, task_name="sandbox", score=False)
        ctx["test_command"] = self.select_command(paths)
        ctx["full_run"] = False  # the selected feature tests read src directly; no rebuild needed
        return render_template(self.verifier_template, ctx)

    def support_files(self) -> dict[str, str]:
        return {name: (_TEMPLATES / name).read_text(encoding="utf-8")
                for name in ("compute_reward.py", "tf-vitest-reporter.mjs")}

    def outcomes_path(self) -> str:
        return "/logs/verifier/outcomes.jsonl"

    def verifier_setup(self) -> list[str]:
        return ["RUN mkdir -p /opt/pristine && cp -a /app /opt/pristine/app"]

    def f2p_filter(self, ids: list[str]) -> list[str]:
        # type-check entries of the hidden test file are not scored: exact types are not part of a specification
        return [i for i in ids if ":typecheck::" not in i]

    def agent_test_command(self, target: str) -> str:
        return f"pnpm vitest run {target}"
