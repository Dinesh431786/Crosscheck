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
from pathlib import Path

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
