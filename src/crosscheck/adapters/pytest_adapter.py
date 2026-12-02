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
    return (f'python -P -m pytest -p tf_reportlog -p no:cacheprovider -q{pinned} '
            f'--confcutdir="/app/{test_dir}" {targets}')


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
