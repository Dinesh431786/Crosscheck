"""pytest adapter: outcomes captured by the bundled tf_reportlog plugin."""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

_TEMPLATES = Path(str(files("triadforge") / "templates" / "tests"))


class PytestAdapter:
    name = "pytest"

    def test_command(self, test_dir: str) -> str:
        return f'python -m pytest -p tf_reportlog -p no:cacheprovider -q "/app/{test_dir}"'

    def select_command(self, paths: list[str]) -> str:
        quoted = " ".join(f'"/app/{p}"' for p in paths)
        return f"python -m pytest -p tf_reportlog -p no:cacheprovider -q {quoted}"

    def support_files(self) -> dict[str, str]:
        return {
            name: (_TEMPLATES / name).read_text(encoding="utf-8")
            for name in ("compute_reward.py", "tf_reportlog.py")
        }

    def outcomes_path(self) -> str:
        return "/logs/verifier/outcomes.jsonl"
