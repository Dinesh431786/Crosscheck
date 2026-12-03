"""pytest adapter: outcomes captured by the bundled tf_reportlog plugin.

The command is hardened against an agent that leaves files in /app to forge a perfect score:
- `python -P` keeps /app off sys.path, so an /app/pytest.py or /app/tf_reportlog.py cannot shadow
  the real pytest or the outcome plugin (PYTHONPATH=/tests still provides the plugin);
- `-c <pristine config> --rootdir=/app` reads the repository's own pytest configuration from the
  verifier image, so a pytest.ini or an edited pyproject.toml in /app is ignored;
- `--confcutdir=/app/<test_dir>` stops conftest.py discovery at the restored test directory, so a
  conftest.py placed above it cannot rewrite test reports.
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path, PurePosixPath

_TEMPLATES = Path(str(files("crosscheck") / "templates" / "tests"))
PRISTINE = "/opt/pristine"


def _pytest(targets: str, test_dir: str, config: str | None) -> str:
    pinned = f' -c "{PRISTINE}/{config}" --rootdir=/app' if config else ""
    # PYTEST_DISABLE_PLUGIN_AUTOLOAD: a *.dist-info with a pytest11 entry point planted anywhere on sys.path
    # (e.g. /app/src, which the editable install adds) is not loaded; our own plugin is loaded with -p
    return (f'PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -P -m pytest -p tf_reportlog -p no:cacheprovider -q{pinned} '
            f'--confcutdir="/app/{test_dir}" {targets}')


# Empty site hooks in the verifier's site-packages. site-packages comes before /app/src on sys.path, so these
# shadow a sitecustomize.py / usercustomize.py an agent plants in the repository.
_SHADOW_SITE_HOOKS = ('RUN python -c "import pathlib, site; d = pathlib.Path(site.getsitepackages()[0]); '
                      "[(d / n).write_text('') for n in ('sitecustomize.py', 'usercustomize.py')]\"")


class PytestAdapter:
    name = "pytest"
    language = "python"
    runner = "pytest"
    source_suffixes = (".py",)
    verifier_template = "tests/test.sh.j2"
    pristine_readonly = ("/opt/pristine",)

    def feature_test_path(self, test_dir: str, slug: str) -> str:
        return f"{test_dir}/test_tf_{slug.replace('-', '_')}.py"

    def is_feature_test(self, path: str, test_dir: str) -> bool:
        p = PurePosixPath(path)
        return path.startswith(f"{test_dir.rstrip('/')}/") and p.name.startswith("test_tf_") and p.suffix == ".py"

    def select_script(self, profile, paths: list[str]) -> str:
        exports = " ".join(f"{k}={v}" for k, v in profile.env.items())
        return ("mkdir -p /logs/verifier && "
                f'cp /tests/test_tf_*.py "/app/{profile.test_dir}/" 2>/dev/null; '
                f"export PYTHONPATH=/tests TF_REPORT={self.outcomes_path()} {exports}; "
                f"{self.select_command(paths, profile.test_dir, profile.test_config)}"
                " > /logs/verifier/pytest.log 2>&1")

    def f2p_filter(self, ids: list[str]) -> list[str]:
        return list(ids)

    def agent_test_command(self, target: str) -> str:
        return f"python -m pytest -q -p no:cacheprovider {target}"

    def test_command(self, test_dir: str, config: str | None = None) -> str:
        return _pytest(f'"/app/{test_dir}"', test_dir, config)

    def select_command(self, paths: list[str], test_dir: str = "tests", config: str | None = None) -> str:
        return _pytest(" ".join(f'"/app/{p}"' for p in paths), test_dir, config)

    def support_files(self) -> dict[str, str]:
        return {
            name: (_TEMPLATES / name).read_text(encoding="utf-8")
            for name in ("compute_reward.py", "tf_reportlog.py")
        }

    def outcomes_path(self) -> str:
        return "/logs/verifier/outcomes.jsonl"

    def verifier_setup(self) -> list[str]:
        return [_SHADOW_SITE_HOOKS]
