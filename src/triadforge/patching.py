"""Unified-diff helpers shared by diversity measurement and mutation testing."""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def touched_files(patch: str) -> list[str]:
    files = []
    for line in patch.splitlines():
        if line.startswith("+++ ") and line[4:].strip() != "/dev/null":
            files.append(re.sub(r"^b/", "", line[4:].strip()))
    return files


def added_lines(patch: str) -> dict[str, set[int]]:
    """New-file line numbers of added ('+') lines, per file."""
    result: dict[str, set[int]] = {}
    current, line_no = None, 0
    for line in patch.splitlines():
        if line.startswith("+++ "):
            path = line[4:].strip()
            current = None if path == "/dev/null" else re.sub(r"^b/", "", path)
            if current:
                result.setdefault(current, set())
        elif (match := _HUNK.match(line)) and current:
            line_no = int(match.group(1))
        elif current and line.startswith("+"):
            result[current].add(line_no)
            line_no += 1
        elif current and line.startswith(" "):
            line_no += 1
    return result


def patched_files(repo_dir: Path, patch: str) -> dict[str, str]:
    """Contents of every file the patch touches, after applying it to copies (repo_dir is untouched)."""
    with tempfile.TemporaryDirectory() as tmp:
        for rel in touched_files(patch):
            source = Path(repo_dir) / rel
            if source.exists():
                (Path(tmp) / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(source, Path(tmp) / rel)
        patch_file = Path(tmp) / ".tf.patch"
        patch_file.write_text(patch, encoding="utf-8", newline="\n")
        subprocess.run(["git", "apply", "--unsafe-paths", str(patch_file)], cwd=tmp, capture_output=True, check=True)
        return {
            rel: (Path(tmp) / rel).read_text(encoding="utf-8")
            for rel in touched_files(patch)
            if (Path(tmp) / rel).exists()
        }
